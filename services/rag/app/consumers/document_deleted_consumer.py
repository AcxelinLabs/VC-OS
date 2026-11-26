"""Delete what RAG derived from a deleted document (specs F29-NR-16).

On ``vc.document.deleted`` (tenant-bound session, RLS): the document's chunk rows, its Qdrant
points, its chunks in THIS instance's in-memory BM25 index, and the embedding-cache entries of its
chunk texts. Every step is idempotent. One consumer group per instance, because each instance holds
its own BM25 index (like the tenant-erasure consumer). Clients are opened lazily on the consumer's
own event loop and closed there (``cleanup``).
"""

from __future__ import annotations

import os
import socket

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.embedder import _text_cache_key
from app.models.document_chunk import DocumentChunk
from shared.auth.jwt_policy import TenantClass, tenant_class_of
from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import DocumentDeletedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)


def build_document_deleted_consumer(bm25, qdrant, *, redis_factory=None, session_factory=None,
                                    **overrides) -> TenantEventConsumer:
    state: dict = {}

    async def _redis():
        if "redis" not in state:
            if redis_factory is not None:
                state["redis"] = await redis_factory()
            else:
                import redis.asyncio as aioredis

                from app.core.embedder import REDIS_URL

                state["redis"] = await aioredis.from_url(REDIS_URL, decode_responses=False)
        return state["redis"]

    async def handle(event: DocumentDeletedEvent, db: AsyncSession) -> None:
        from shared.observability.metrics import DOCUMENT_DERIVATIVES_DELETED_TOTAL

        tenant, doc = event.tenant_id, event.document_id
        if tenant_class_of(tenant) == TenantClass.STARTUP:
            # F30-NR-21: startup documents are never deleted (retention never sends this for them;
            # the DB trigger would refuse it too). Only whole-tenant erasure removes them.
            from shared.observability.metrics import DOCUMENT_DELETIONS_REFUSED_TOTAL

            DOCUMENT_DELETIONS_REFUSED_TOTAL.labels(service="rag").inc()
            logger.warning("rag_document_delete_refused", reason="startup_workspace")
            return
        rows = (await db.execute(select(DocumentChunk.id, DocumentChunk.text).where(
            DocumentChunk.tenant_id == tenant, DocumentChunk.document_id == doc))).all()
        await qdrant.delete_document(tenant_id=tenant, document_id=str(doc))
        removed_bm25 = bm25.remove_chunks(tenant, {str(r.id) for r in rows})
        keys = {_text_cache_key(tenant, r.text) for r in rows if r.text}
        removed_keys = int(await (await _redis()).delete(*keys)) if keys else 0
        await db.execute(delete(DocumentChunk).where(DocumentChunk.tenant_id == tenant, DocumentChunk.document_id == doc))
        for store, n in (("chunks", len(rows)), ("bm25", removed_bm25), ("cache", removed_keys)):
            if n:
                DOCUMENT_DERIVATIVES_DELETED_TOTAL.labels(store=store).inc(n)
        logger.info("rag_document_deleted", chunks=len(rows), bm25=removed_bm25, cache_keys=removed_keys)

    async def cleanup() -> None:
        if "redis" in state:
            await state.pop("redis").aclose()
        await qdrant.close()

    options = dict(
        topic=str(KafkaTopic.DOCUMENT_DELETED),
        group_id=f"rag-document-deleted-{os.getenv('HOSTNAME') or socket.gethostname()}",
        event_model=DocumentDeletedEvent,
        handler=handle,
        dead_letter_topic=str(KafkaTopic.DOCUMENT_DEADLETTER),
        session_factory=session_factory,
        cleanup=cleanup,
    )
    options.update(overrides)
    return TenantEventConsumer(**options)
