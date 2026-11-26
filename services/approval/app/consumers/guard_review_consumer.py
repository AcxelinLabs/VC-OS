"""Create a pending review item for every guard-flagged AI result (specs F02-NR-03).

Consumes ``vc.guard.review_requested`` with the shared ``TenantEventConsumer`` (tenant-bound
session, RLS applies; events without a tenant are dead-lettered). Idempotent: a redelivered
event does not create a second pending item for the same result.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.notify import default_notify, notify_roles
from app.models.review_item import ReviewItem
from shared.db.session import TenantSessionLocal
from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import GuardReviewRequestedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)

ACTION_TYPE = "guard_review"
_TITLES = {
    "startup_score": "AI guardrails flagged a startup score",
    "risk_assessment": "AI guardrails flagged a risk assessment",
    "memo": "AI guardrails flagged a memo",
    "market_analysis": "AI guardrails flagged a market analysis",
    "financial_snapshot": "AI guardrails flagged a financial extraction",
    "document_entities": "AI guardrails flagged a document's entity extraction",
    "raw_document": "Hidden text found in an uploaded document",     # F02-T06 (ingestion)
}


async def handle_guard_review(event: GuardReviewRequestedEvent, db: AsyncSession, notify=default_notify) -> None:
    existing = (await db.execute(select(ReviewItem.id).where(
        ReviewItem.tenant_id == event.tenant_id,
        ReviewItem.entity_id == event.entity_id,
        ReviewItem.action_type == ACTION_TYPE,
        ReviewItem.status == "pending",
    ))).first()
    if existing:
        return
    db.add(ReviewItem(
        tenant_id=event.tenant_id,
        entity_id=event.entity_id,
        entity_type=event.entity_type,
        action_type=ACTION_TYPE,
        status="pending",
        priority=2,
        title=_TITLES.get(event.entity_type, "AI guardrails flagged a result"),
        # reason codes only — no document or model text (F02-R-07)
        description="Reason codes: " + ", ".join(event.codes),
        context_json={"purpose": event.purpose, "codes": event.codes, "event_id": str(event.event_id)},
        assigned_roles=["partner", "admin"],
        requested_by=event.requested_by or "vcos-guard",
    ))
    await db.flush()
    # F29-NR-10: tell the assigned roles (fixed title in IAM; no item text leaves this service)
    notify_roles(notify, tenant_id=event.tenant_id, kind="review_assigned", entity_id=str(event.entity_id),
                 roles=["partner", "admin"])
    logger.info("guard_review_item_created", entity_type=event.entity_type, entity_id=str(event.entity_id))


def build_guard_review_consumer(**overrides) -> TenantEventConsumer:
    notify = overrides.pop("notify", default_notify)

    async def handler(event, db):
        await handle_guard_review(event, db, notify)

    options = dict(
        topic=str(KafkaTopic.GUARD_REVIEW_REQUESTED),
        group_id="approval-guard-review",
        event_model=GuardReviewRequestedEvent,
        handler=handler,
        dead_letter_topic=str(KafkaTopic.GUARD_DEADLETTER),
        session_factory=TenantSessionLocal,
    )
    options.update(overrides)
    return TenantEventConsumer(**options)
