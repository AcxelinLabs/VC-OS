"""Kafka consumer for the vc.ingestion.raw topic.

Listens for IngestionRawEvents, fetches the parsed document text from Postgres, then
drives the entity resolution pipeline.

Since F01-T08 the loop is the shared ``TenantEventConsumer``: every event is handled in a
session bound to the event's ``tenant_id`` (Postgres RLS applies), events without a
tenant are dead-lettered, and failures are retried then dead-lettered. The consumer runs
in a background thread started by the FastAPI lifespan.
"""
from __future__ import annotations

import os
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.canonicalizer import Canonicalizer
from app.core.entity_service import EntityService
from app.core.graph_builder import GraphBuilder
from shared.db.session import TenantSessionLocal
from shared.tenancy.ai_policy import ai_policy_for
from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import IngestionRawEvent
from shared.events.topics import KafkaTopic
from shared.llm.guard import BoundGuard, GuardContext, guarded_llm
from shared.utils.logging import get_logger

logger = get_logger(__name__)

_GROUP_ID = "entity-resolution"
_TOPIC = str(KafkaTopic.INGESTION_RAW)  # "vc.ingestion.raw"

_PARSED_TEXT_QUERY = text(
    # The tenant filter stays as defence in depth; RLS enforces it independently.
    "SELECT parsed_text FROM raw_documents WHERE id = :doc_id AND tenant_id = :tenant_id LIMIT 1"
)

_consumer: TenantEventConsumer | None = None


def _build_entity_service() -> EntityService:
    """Construct an EntityService with production dependencies."""
    graph_builder = GraphBuilder(
        uri=os.getenv("NEO4J_URI", "bolt://neo4j:7687"),
        user=os.getenv("NEO4J_USER", "neo4j"),
        password=os.getenv("NEO4J_PASSWORD", "password"),
    )
    canonicalizer = Canonicalizer()
    return EntityService(graph_builder=graph_builder, canonicalizer=canonicalizer)


async def fetch_parsed_text(db: AsyncSession, document_id: uuid.UUID, tenant_id: str) -> str | None:
    """Parsed text of the tenant's document, or None (absent, or another tenant's)."""
    row = (await db.execute(_PARSED_TEXT_QUERY, {"doc_id": str(document_id), "tenant_id": tenant_id})).fetchone()
    return None if row is None else row[0]


def guard_for_event(event: IngestionRawEvent, ai_policy: str = "default") -> BoundGuard:
    """The AI guard bound to the EVENT's tenant (from the envelope, never from content), with the
    tenant's AI policy (F29-NR-07)."""
    return guarded_llm.bind(GuardContext(tenant_id=event.tenant_id, purpose="entity",
                                         user_sub="system:entity-consumer", tenant_ai_policy=ai_policy))


def make_handler(entity_service: EntityService, guard_factory=guard_for_event):
    async def handle(event: IngestionRawEvent, db: AsyncSession) -> None:
        parsed_text = await fetch_parsed_text(db, event.document_id, event.tenant_id)
        if parsed_text is None:
            logger.warning("entity_consumer_document_not_found",
                           document_id=str(event.document_id), tenant=event.tenant_id)
            return
        # A model failure raises here; TenantEventConsumer retries, then dead-letters (fail closed).
        await entity_service.process_document(
            document_id=event.document_id, tenant_id=event.tenant_id, text=parsed_text, db=db,
            llm=guard_factory(event, await ai_policy_for(event.tenant_id, db)),
        )
        # commit happens when the tenant session closes (shared.db.session.tenant_session)

    return handle


def build_consumer(entity_service: EntityService, guard_factory=guard_for_event, **overrides) -> TenantEventConsumer:
    options = dict(
        topic=_TOPIC,
        group_id=_GROUP_ID,
        event_model=IngestionRawEvent,
        handler=make_handler(entity_service, guard_factory),
        dead_letter_topic=str(KafkaTopic.INGESTION_DEADLETTER),
        session_factory=TenantSessionLocal,
    )
    options.update(overrides)
    return TenantEventConsumer(**options)


# ---------------------------------------------------------------------------
# Public API used by FastAPI lifespan
# ---------------------------------------------------------------------------


def start_consumer():
    """Start the Kafka consumer in a background daemon thread; returns the thread."""
    global _consumer
    service = _build_entity_service()
    # The consumer's Neo4j driver is used on the consumer thread's loop: close it there on stop.
    _consumer = build_consumer(service, cleanup=service._graph.close)
    thread = _consumer.start()
    logger.info("Entity Kafka consumer thread started")
    return thread


def stop_consumer() -> None:
    """Signal the consumer loop to stop and wait for it."""
    if _consumer is not None:
        _consumer.stop()
    logger.info("Entity Kafka consumer stop signal sent")
