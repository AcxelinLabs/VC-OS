"""Founder quota (specs F06-NR-02/03/07/08, rules F06-R-02/R-04).

A unit is reserved BEFORE work starts, under a per-workspace transaction lock (parallel requests cannot
both take the last unit), then committed when the work produced output or released when it did not.
Counted: committed reservations plus pending ones that have not expired, created in the last
``window_days`` (rolling window). The plan comes only from the server-side ``tenant_plans`` row; a
missing, canceled or expired plan means Free (fail safe). Nothing from the client affects the decision.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from shared.billing.plans import COUNTED_ACTIONS, FREE, plans

from app.models.billing import QuotaReservation, TenantPlan

PENDING_TTL = timedelta(minutes=15)


class QuotaExhausted(Exception):
    def __init__(self, used: int, limit: int, resets_at: datetime | None) -> None:
        super().__init__("quota exhausted")
        self.used, self.limit, self.resets_at = used, limit, resets_at


class ReservationNotFound(Exception):
    pass


@dataclass(frozen=True)
class QuotaState:
    plan: str
    action: str
    used: int
    limit: int
    window_days: int
    resets_at: datetime | None       # when the oldest counted review leaves the window (None: nothing counted)


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


async def current_plan(db: AsyncSession, tenant_id: str, now: datetime | None = None) -> str:
    row = (await db.execute(select(TenantPlan).where(TenantPlan.tenant_id == tenant_id))).scalar_one_or_none()
    now = now or _now()
    if row is None or row.status != "active" or (row.valid_until is not None and row.valid_until <= now):
        return FREE
    return row.plan if row.plan in plans().plans else FREE


async def state(db: AsyncSession, tenant_id: str, action: str, now: datetime | None = None) -> QuotaState:
    if action not in COUNTED_ACTIONS:
        raise ValueError(f"not a counted action: {action}")
    now = now or _now()
    cfg = plans()
    plan = await current_plan(db, tenant_id, now)
    start = now - timedelta(days=cfg.window_days)
    counted = (QuotaReservation.tenant_id == tenant_id, QuotaReservation.action == action,
               QuotaReservation.created_at > start,
               or_(QuotaReservation.status == "committed",
                   (QuotaReservation.status == "pending") & (QuotaReservation.expires_at > now)))
    used, oldest = (await db.execute(select(func.count(), func.min(QuotaReservation.created_at)).where(*counted))).one()
    return QuotaState(plan=plan, action=action, used=int(used), limit=cfg.limit_for(plan, action),
                      window_days=cfg.window_days,
                      resets_at=(oldest + timedelta(days=cfg.window_days)) if oldest else None)


async def reserve(db: AsyncSession, tenant_id: str, action: str, user_id: str,
                  now: datetime | None = None) -> tuple[QuotaReservation, QuotaState]:
    """Atomically check and take one unit (F06-NR-02). Raises QuotaExhausted (→ HTTP 402, no work done)."""
    from shared.observability.metrics import QUOTA_DECISIONS_TOTAL

    now = now or _now()
    # one reservation at a time per workspace and action: the check and the insert are one decision
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"quota:{tenant_id}:{action}"})
    st = await state(db, tenant_id, action, now)
    if st.used >= st.limit:
        QUOTA_DECISIONS_TOTAL.labels(action=action, outcome="exhausted").inc()
        raise QuotaExhausted(st.used, st.limit, st.resets_at)
    row = QuotaReservation(id=uuid.uuid4(), tenant_id=tenant_id, action=action, status="pending", user_id=user_id,
                           expires_at=now + PENDING_TTL, created_at=now)
    db.add(row)
    await db.flush()
    QUOTA_DECISIONS_TOTAL.labels(action=action, outcome="reserved").inc()
    return row, QuotaState(st.plan, action, st.used + 1, st.limit, st.window_days, st.resets_at or row.created_at
                           + timedelta(days=st.window_days))


async def finish(db: AsyncSession, tenant_id: str, reservation_id: uuid.UUID, outcome: str) -> QuotaReservation:
    """commit (output produced) or release (refused / failed before output). Idempotent per outcome."""
    from shared.observability.metrics import QUOTA_DECISIONS_TOTAL

    assert outcome in ("committed", "released")
    row = (await db.execute(select(QuotaReservation).where(
        QuotaReservation.id == reservation_id, QuotaReservation.tenant_id == tenant_id).with_for_update())).scalar_one_or_none()
    if row is None:
        raise ReservationNotFound()
    if row.status == outcome:
        return row
    if row.status != "pending":
        raise ValueError(f"reservation is already {row.status}")
    row.status = outcome
    await db.flush()
    QUOTA_DECISIONS_TOTAL.labels(action=row.action, outcome=outcome).inc()
    return row
