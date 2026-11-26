"""Founder quota API (specs F06-T03). Startup workspaces only; the tenant and the plan come from the verified
token and the server-side plan row — never from the request (F06-NR-08). The memo service calls reserve →
(generate) → commit / release with the founder's own token.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.jwt_policy import TenantClass, tenant_class_of
from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import get_tenant_db

from app.core import quota

router = APIRouter(prefix="/v1/quota", tags=["quota"])
Db = Annotated[AsyncSession, Depends(get_tenant_db)]
Me = Annotated[CurrentUser, Depends(get_current_user)]


class QuotaOut(BaseModel):
    plan: str
    action: str
    used: int
    limit: int
    remaining: int
    window_days: int
    resets_at: str | None


class ReserveIn(BaseModel):
    action: Literal["improvement_memo"]


class ReservationOut(BaseModel):
    reservation_id: str
    quota: QuotaOut


def _startup(user: CurrentUser) -> None:
    if tenant_class_of(user.tenant_id) != TenantClass.STARTUP:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Quotas apply to startup workspaces.")


def _out(st: quota.QuotaState) -> QuotaOut:
    return QuotaOut(plan=st.plan, action=st.action, used=st.used, limit=st.limit, remaining=max(0, st.limit - st.used),
                    window_days=st.window_days, resets_at=st.resets_at.isoformat() if st.resets_at else None)


@router.get("", response_model=QuotaOut)
async def get_quota(user: Me, db: Db, action: Literal["improvement_memo"] = "improvement_memo") -> QuotaOut:
    _startup(user)
    return _out(await quota.state(db, user.tenant_id, action))


@router.post("/reserve", response_model=ReservationOut, status_code=status.HTTP_201_CREATED)
async def reserve(body: ReserveIn, user: Me, db: Db) -> ReservationOut:
    _startup(user)
    try:
        row, st = await quota.reserve(db, user.tenant_id, body.action, user.sub)
    except quota.QuotaExhausted as exc:
        when = f" The next review is available on {exc.resets_at:%Y-%m-%d %H:%M} UTC." if exc.resets_at else ""
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED,
                            f"You have used {exc.used} of {exc.limit} feedback reviews in the last 30 days.{when} "
                            "Upgrade your plan on the Plan page for more.") from None
    return ReservationOut(reservation_id=str(row.id), quota=_out(st))


@router.post("/{reservation_id}/{outcome}", response_model=dict)
async def finish(reservation_id: uuid.UUID, outcome: Literal["commit", "release"], user: Me, db: Db) -> dict:
    _startup(user)
    try:
        row = await quota.finish(db, user.tenant_id, reservation_id, "committed" if outcome == "commit" else "released")
    except quota.ReservationNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Reservation not found.") from None
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return {"reservation_id": str(row.id), "status": row.status}
