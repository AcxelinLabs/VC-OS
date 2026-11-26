"""Apply human decisions on memo approval items (specs F07-NR-03/05/10/11).

Consumes ``vc.approval.decided`` (tenant-bound session, RLS). Only ``publish_memo`` decisions on
``memo`` entities are handled; the approval service has already checked the reviewer's role
(partner or admin). A decision is applied only when the memo is still ``pending_approval`` and the
decision names the submitted version — otherwise it is ignored, counted and logged (stale,
replayed or forged events change nothing). The submitter is told in-app (fixed title, no text).

Idempotent: a redelivered decision finds the memo no longer pending and is ignored; the
notification id is derived from the review item, so IAM stores it once.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import approval_state
from app.models.memo import Memo
from shared.db.session import TenantSessionLocal
from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import ApprovalDecidedEvent, NotificationRequestedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)

ACTION_TYPE = "publish_memo"
ENTITY_TYPE = "memo"
_NAMESPACE = uuid.UUID("3c8e5b1a-7f24-4d0e-9a6b-51c2d8e4f907")


def default_notify(topic, event, key=None) -> None:
    from shared.events.producer import kafka_producer

    kafka_producer.publish(topic, event, key)


async def handle_decision(event: ApprovalDecidedEvent, db: AsyncSession, notify=default_notify) -> str:
    """Returns the transition applied, or ``ignored:<reason>`` / ``skipped``."""
    from shared.observability.metrics import MEMO_APPROVAL_TRANSITIONS_TOTAL, MEMO_DECISIONS_IGNORED_TOTAL

    if event.action_type != ACTION_TYPE or event.entity_type != ENTITY_TYPE:
        return "skipped"
    memo = (await db.execute(select(Memo).where(
        Memo.id == event.entity_id, Memo.tenant_id == event.tenant_id).with_for_update())).scalar_one_or_none()
    if memo is None:
        MEMO_DECISIONS_IGNORED_TOTAL.labels(reason="not_found").inc()
        logger.warning("memo_decision_ignored", reason="not_found", memo_id=str(event.entity_id))
        return "ignored:not_found"
    outcome = approval_state.apply_decision(memo, decision=event.decision, version=event.entity_version,
                                            decided_by=event.decided_by, reason=event.comment)
    if not outcome.applied:
        MEMO_DECISIONS_IGNORED_TOTAL.labels(reason=outcome.ignored_reason).inc()
        logger.warning("memo_decision_ignored", reason=outcome.ignored_reason, memo_id=str(memo.id),
                       memo_status=memo.status, event_version=event.entity_version)
        return f"ignored:{outcome.ignored_reason}"
    await db.flush()
    MEMO_APPROVAL_TRANSITIONS_TOTAL.labels(transition=outcome.transition).inc()
    if memo.submitted_by:
        kind = "memo_approved" if outcome.transition == "approved" else "memo_returned"
        notify(KafkaTopic.NOTIFICATION_REQUESTED, NotificationRequestedEvent(
            event_id=uuid.uuid5(_NAMESPACE, f"{event.tenant_id}|{event.review_item_id}|{kind}"),
            tenant_id=event.tenant_id, kind=kind, recipient_sub=memo.submitted_by, entity_id=str(memo.id)),
            event.tenant_id)
    logger.info("memo_decision_applied", memo_id=str(memo.id), transition=outcome.transition,
                version=memo.current_version)
    return outcome.transition


def build_approval_decided_consumer(**overrides) -> TenantEventConsumer:
    notify = overrides.pop("notify", default_notify)

    async def handler(event, db):
        await handle_decision(event, db, notify)

    options = dict(
        topic=str(KafkaTopic.APPROVAL_DECIDED),
        group_id="memo-approval-decided",
        event_model=ApprovalDecidedEvent,
        handler=handler,
        dead_letter_topic=str(KafkaTopic.APPROVAL_DEADLETTER),
        session_factory=TenantSessionLocal,
    )
    options.update(overrides)
    return TenantEventConsumer(**options)
