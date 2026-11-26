"""Act on admin decisions about quarantined documents (specs F02-T05, F02-NR-07).

Consumes ``vc.approval.decided`` with the shared ``TenantEventConsumer`` (session bound to the
event's tenant, RLS applies; events without a tenant are dead-lettered). Only decisions on
``document_quarantine`` review items are handled:

* approved           → release a MASKED copy (C4 spans replaced) and index it;
* rejected           → keep the document quarantined (nothing is ever indexed);
* revision_requested → no change.

Idempotent: a document that is no longer quarantined (or already "kept") is left alone.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ingestion_service import IngestionService
from app.models.raw_document import RawDocument
from shared.db.session import TenantSessionLocal
from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import ApprovalDecidedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)

ACTION_TYPE = "document_quarantine"
ENTITY_TYPE = "raw_document"

_consumer: TenantEventConsumer | None = None


def make_handler(service_factory=IngestionService):
    async def handle(event: ApprovalDecidedEvent, db: AsyncSession) -> None:
        if event.action_type != ACTION_TYPE or event.entity_type != ENTITY_TYPE:
            return
        doc = (await db.execute(select(RawDocument).where(
            RawDocument.id == event.entity_id, RawDocument.tenant_id == event.tenant_id,
        ))).scalar_one_or_none()
        if doc is None:
            logger.warning("quarantine_decision_document_not_found", document_id=str(event.entity_id))
            return
        service = service_factory(db=db)
        if event.decision == "approved":
            await service.release_masked(doc, event.decided_by)
        elif event.decision == "rejected":
            await service.keep_quarantined(doc, event.decided_by)

    return handle


def build_consumer(service_factory=IngestionService, **overrides) -> TenantEventConsumer:
    options = dict(
        topic=str(KafkaTopic.APPROVAL_DECIDED),
        group_id="ingestion-quarantine-decisions",
        event_model=ApprovalDecidedEvent,
        handler=make_handler(service_factory),
        dead_letter_topic=str(KafkaTopic.APPROVAL_DEADLETTER),
        session_factory=TenantSessionLocal,
    )
    options.update(overrides)
    return TenantEventConsumer(**options)


def start_consumer():
    global _consumer
    _consumer = build_consumer()
    thread = _consumer.start()
    logger.info("ingestion_quarantine_decision_consumer_started")
    return thread


def stop_consumer() -> None:
    if _consumer is not None:
        _consumer.stop()
