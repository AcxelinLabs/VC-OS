"""Drop a tenant's in-memory BM25 index when the tenant is erased (specs F01-T11).

Qdrant points, document chunks and cache keys are deleted by the IAM erasure job itself;
only this process's memory has to be cleared here. Built on the shared
``TenantEventConsumer`` so the event is validated and bad messages are dead-lettered.
Each RAG instance needs its own consumer group so EVERY instance clears its memory.
"""

from __future__ import annotations

import os
import socket

from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import TenantErasedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)


def build_erasure_consumer(bm25, session_factory=None, **overrides) -> TenantEventConsumer:
    async def handle(event: TenantErasedEvent, db) -> None:
        removed = bm25.drop_tenant(event.tenant_id)
        logger.info("rag_tenant_erased", erasure_id=str(event.erasure_id), bm25_chunks_dropped=removed)

    options = dict(
        topic=str(KafkaTopic.TENANT_ERASED),
        # one group per instance: every instance must drop its own in-memory index
        group_id=f"rag-tenant-erasure-{os.getenv('HOSTNAME') or socket.gethostname()}",
        event_model=TenantErasedEvent,
        handler=handle,
        dead_letter_topic=str(KafkaTopic.TENANT_DEADLETTER),
        session_factory=session_factory,
    )
    options.update(overrides)
    return TenantEventConsumer(**options)
