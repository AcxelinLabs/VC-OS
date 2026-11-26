"""Mark memo citations whose source document was deleted under retention (specs F29-NR-16).

Memos are kept work products; their citations hold only the claim, the file name, page and chunk id
(no document text). On ``vc.document.deleted`` (tenant-bound session, RLS), every citation of the
tenant's CURRENT memos with ``source_document_id`` equal to the deleted document gets
``source_deleted: true``, so the memo page can say the source is gone. Saved memo versions are
historical snapshots and are not changed. Citations created before 2026-11-20 carry no document id
and cannot be marked. Idempotent.
"""

from __future__ import annotations

import copy

from sqlalchemy import String, cast, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.memo import Memo
from shared.db.session import TenantSessionLocal
from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import DocumentDeletedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)


def mark_deleted_source(sections: dict, document_id: str) -> tuple[dict, int]:
    """A copy of ``sections`` with matching citations marked; returns (sections, marked count)."""
    marked = 0
    out = copy.deepcopy(sections)
    for section in (out or {}).values():
        if not isinstance(section, dict):
            continue
        for citation in section.get("citations") or []:
            if citation.get("source_document_id") == document_id and not citation.get("source_deleted"):
                citation["source_deleted"] = True
                marked += 1
    return out, marked


async def handle_document_deleted(event: DocumentDeletedEvent, db: AsyncSession) -> None:
    from shared.observability.metrics import DOCUMENT_DERIVATIVES_DELETED_TOTAL

    doc = str(event.document_id)
    memos = (await db.execute(select(Memo).where(
        Memo.tenant_id == event.tenant_id, cast(Memo.sections_json, String).contains(doc)))).scalars().all()
    total = 0
    for memo in memos:
        sections, marked = mark_deleted_source(memo.sections_json, doc)
        if marked:
            memo.sections_json = sections           # reassign: JSON column change detection
            total += marked
    if total:
        DOCUMENT_DERIVATIVES_DELETED_TOTAL.labels(store="memo_citations_marked").inc(total)
    logger.info("memo_citations_marked", memos=len(memos), citations=total)


def build_document_deleted_consumer(**overrides) -> TenantEventConsumer:
    options = dict(
        topic=str(KafkaTopic.DOCUMENT_DELETED),
        group_id="memo-document-deleted",
        event_model=DocumentDeletedEvent,
        handler=handle_document_deleted,
        dead_letter_topic=str(KafkaTopic.DOCUMENT_DEADLETTER),
        session_factory=TenantSessionLocal,
    )
    options.update(overrides)
    return TenantEventConsumer(**options)
