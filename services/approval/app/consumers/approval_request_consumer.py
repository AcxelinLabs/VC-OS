"""Create review items for approval requests from other services (specs F07-NR-02, NR-09).

Consumes ``vc.approval.requested`` (tenant-bound session, RLS). Today the only request type is a
memo submitted for approval → a ``publish_memo`` item for partners and admins. Users cannot create
such items through the queue API (system-only action), so a decision on one always refers to a
real submission. Idempotent: one pending item per memo and version. The reviewers are notified
in-app with a fixed title (no memo text leaves the service).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.notify import default_notify, notify_roles
from app.models.review_item import ReviewItem
from shared.db.session import TenantSessionLocal
from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import ApprovalRequestedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)

REVIEWER_ROLES = ["partner", "admin"]


async def handle_approval_request(event: ApprovalRequestedEvent, db: AsyncSession, notify=default_notify) -> bool:
    """Returns True when a new item was created."""
    from shared.observability.metrics import APPROVAL_ITEMS_CREATED_TOTAL

    pending = (await db.execute(select(ReviewItem).where(
        ReviewItem.tenant_id == event.tenant_id,
        ReviewItem.entity_id == event.entity_id,
        ReviewItem.action_type == event.action_type,
        ReviewItem.status == "pending",
    ))).scalars().all()
    if any((item.context_json or {}).get("version") == event.entity_version for item in pending):
        return False
    codes = list(event.codes)
    description = f"Version {event.entity_version} was submitted for approval."
    if event.review_required:
        description += " The AI guardrails flagged this memo" + (f" ({', '.join(codes)})." if codes else ".")
    db.add(ReviewItem(
        tenant_id=event.tenant_id,
        entity_id=event.entity_id,
        entity_type=event.entity_type,
        action_type=event.action_type,
        status="pending",
        priority=2 if event.review_required else 3,
        title=f"Approve memo: {event.title}"[:512],
        description=description,
        context_json={"version": event.entity_version, "review_required": event.review_required,
                      "codes": codes, "event_id": str(event.event_id)},
        assigned_roles=list(REVIEWER_ROLES),
        requested_by=event.requested_by,
    ))
    await db.flush()
    APPROVAL_ITEMS_CREATED_TOTAL.labels(action_type=event.action_type).inc()
    notify_roles(notify, tenant_id=event.tenant_id, kind="review_assigned",
                 entity_id=str(event.entity_id), roles=REVIEWER_ROLES,
                 dedupe_key=f"{event.entity_id}|{event.event_id}")
    logger.info("approval_item_created", action_type=event.action_type, entity_id=str(event.entity_id),
                version=event.entity_version)
    return True


def build_approval_request_consumer(**overrides) -> TenantEventConsumer:
    notify = overrides.pop("notify", default_notify)

    async def handler(event, db):
        await handle_approval_request(event, db, notify)

    options = dict(
        topic=str(KafkaTopic.APPROVAL_REQUESTED),
        group_id="approval-requests",
        event_model=ApprovalRequestedEvent,
        handler=handler,
        dead_letter_topic=str(KafkaTopic.APPROVAL_DEADLETTER),
        session_factory=TenantSessionLocal,
    )
    options.update(overrides)
    return TenantEventConsumer(**options)
