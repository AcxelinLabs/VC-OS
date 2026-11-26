"""Tell the tenant admin about a quarantined document (specs F02-T05, F02-NR-07).

Consumes ``vc.ingestion.quarantined`` (tenant-bound session, RLS; events without a tenant are
dead-lettered) and creates ONE pending, admin-only review item per document. The item carries
reason codes and counts only — never document text. The admin decides:

* approve → ingestion releases a masked copy (C4 spans replaced) and indexes it;
* reject  → the document stays quarantined and is never indexed or sent to a model.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.review_item import ReviewItem
from shared.db.session import TenantSessionLocal
from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import DocumentQuarantinedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)

ACTION_TYPE = "document_quarantine"
ENTITY_TYPE = "raw_document"
_LABELS = {"ssn": "US SSN", "national_insurance": "national insurance no.", "passport": "passport no.",
           "card_number": "payment card no.", "iban": "IBAN", "bank_account": "bank account no.",
           "phi": "health information (PHI)"}


def describe(codes: dict[str, int]) -> str:
    parts = [f"{_LABELS.get(code, code)} ×{n}" for code, n in sorted(codes.items())]
    return ("Sensitive data found: " + ", ".join(parts) + ". The document was not indexed and was not sent to "
            "any AI model. Approve to release a copy with these values masked; reject to keep it quarantined.")


async def handle_quarantine(event: DocumentQuarantinedEvent, db: AsyncSession, notify=None) -> None:
    from app.core.notify import default_notify, notify_roles

    existing = (await db.execute(select(ReviewItem.id).where(
        ReviewItem.tenant_id == event.tenant_id,
        ReviewItem.entity_id == event.document_id,
        ReviewItem.action_type == ACTION_TYPE,
    ))).first()
    if existing:
        return
    db.add(ReviewItem(
        tenant_id=event.tenant_id,
        entity_id=event.document_id,
        entity_type=ENTITY_TYPE,
        action_type=ACTION_TYPE,
        status="pending",
        priority=1,
        title=f"Document quarantined: sensitive data in a {event.file_type.upper()} file",
        description=describe(event.codes),
        context_json={"codes": event.codes, "file_type": event.file_type, "source_type": event.source_type,
                      "event_id": str(event.event_id)},
        assigned_roles=["admin"],
        requested_by=event.requested_by,
    ))
    await db.flush()
    # F29-NR-10: the admins get an in-app notification (fixed title; no codes or file names sent)
    notify_roles(notify or default_notify, tenant_id=event.tenant_id, kind="document_quarantined",
                 entity_id=str(event.document_id), roles=["admin"])
    logger.info("quarantine_review_item_created", document_id=str(event.document_id))


def build_quarantine_consumer(**overrides) -> TenantEventConsumer:
    notify = overrides.pop("notify", None)

    async def handler(event, db):
        await handle_quarantine(event, db, notify)

    options = dict(
        topic=str(KafkaTopic.INGESTION_QUARANTINED),
        group_id="approval-quarantine",
        event_model=DocumentQuarantinedEvent,
        handler=handler,
        dead_letter_topic=str(KafkaTopic.APPROVAL_DEADLETTER),
        session_factory=TenantSessionLocal,
    )
    options.update(overrides)
    return TenantEventConsumer(**options)
