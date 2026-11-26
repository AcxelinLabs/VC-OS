"""Delete what the entity service derived from a deleted document (specs F29-NR-16).

On ``vc.document.deleted`` (tenant-bound session, RLS): the document's entity mentions (they hold
text snippets), then the tenant's canonical entities that have no mention left, and their Neo4j
nodes. Entities still mentioned by other documents are kept. Idempotent. The Neo4j driver is
created lazily on the consumer's own event loop and closed there.
"""

from __future__ import annotations

import os

from sqlalchemy import delete, exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entity import CanonicalEntity, EntityMention
from shared.db.session import TenantSessionLocal
from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import DocumentDeletedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)


def build_document_deleted_consumer(*, graph_factory=None, **overrides) -> TenantEventConsumer:
    state: dict = {}

    def _graph():
        if "graph" not in state:
            if graph_factory is not None:
                state["graph"] = graph_factory()
            else:
                from app.core.graph_builder import GraphBuilder

                state["graph"] = GraphBuilder(uri=os.getenv("NEO4J_URI", "bolt://neo4j:7687"),
                                              user=os.getenv("NEO4J_USER", "neo4j"),
                                              password=os.getenv("NEO4J_PASSWORD", "password"))
        return state["graph"]

    async def handle(event: DocumentDeletedEvent, db: AsyncSession) -> None:
        from shared.observability.metrics import DOCUMENT_DERIVATIVES_DELETED_TOTAL

        tenant = event.tenant_id
        affected = set((await db.execute(select(EntityMention.entity_id).where(
            EntityMention.tenant_id == tenant, EntityMention.document_id == event.document_id))).scalars().all())
        mentions = (await db.execute(delete(EntityMention).where(
            EntityMention.tenant_id == tenant, EntityMention.document_id == event.document_id))).rowcount
        orphans: list = []
        if affected:
            still_mentioned = exists().where(EntityMention.entity_id == CanonicalEntity.id,
                                             EntityMention.tenant_id == tenant)
            orphans = (await db.execute(select(CanonicalEntity.id).where(
                CanonicalEntity.tenant_id == tenant, CanonicalEntity.id.in_(affected), ~still_mentioned))).scalars().all()
        if orphans:
            # entities merged INTO an orphan keep existing; their pointer is cleared (FK is SET NULL too)
            await db.execute(update(CanonicalEntity).where(CanonicalEntity.tenant_id == tenant,
                                                           CanonicalEntity.merged_into_id.in_(orphans))
                             .values(merged_into_id=None))
            await db.execute(delete(CanonicalEntity).where(CanonicalEntity.tenant_id == tenant,
                                                           CanonicalEntity.id.in_(orphans)))
            nodes = await _graph().delete_entity_nodes(tenant, [str(o) for o in orphans])
            DOCUMENT_DERIVATIVES_DELETED_TOTAL.labels(store="entities").inc(len(orphans))
            DOCUMENT_DERIVATIVES_DELETED_TOTAL.labels(store="graph_nodes").inc(nodes)
        if mentions:
            DOCUMENT_DERIVATIVES_DELETED_TOTAL.labels(store="mentions").inc(mentions)
        logger.info("entity_document_deleted", mentions=mentions, entities=len(orphans))

    async def cleanup() -> None:
        if "graph" in state:
            await state.pop("graph").close()

    options = dict(
        topic=str(KafkaTopic.DOCUMENT_DELETED),
        group_id="entity-document-deleted",
        event_model=DocumentDeletedEvent,
        handler=handle,
        dead_letter_topic=str(KafkaTopic.DOCUMENT_DEADLETTER),
        session_factory=TenantSessionLocal,
        cleanup=cleanup,
    )
    options.update(overrides)
    return TenantEventConsumer(**options)
