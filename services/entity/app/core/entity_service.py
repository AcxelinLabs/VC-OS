"""EntityService — orchestrator for the full entity resolution pipeline.

Wires together NER extraction, canonicalisation, graph building and event
publishing into a single ``process_document`` entry point.
"""
from __future__ import annotations

import asyncio
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.canonicalizer import Canonicalizer
from app.core.graph_builder import GraphBuilder
from app.core.ner_extractor import ExtractedEntity, extract_entities
from app.models.entity import CanonicalEntity, EntityMention
from shared.events.producer import kafka_producer
from shared.events.schemas import EntityResolvedEvent
from shared.events.topics import KafkaTopic
from shared.llm.guard import BoundGuard
from shared.llm.guard.review import request_review
from shared.utils.logging import get_logger

logger = get_logger(__name__)

REVIEW_ENTITY_TYPE = "document_entities"


class EntityService:
    """High-level orchestrator for entity resolution.

    Parameters
    ----------
    graph_builder:
        An initialised :class:`~app.core.graph_builder.GraphBuilder` instance.
    canonicalizer:
        An initialised :class:`~app.core.canonicalizer.Canonicalizer` instance.
    review_publisher:
        Optional publish function for guard review requests (default: the Kafka producer).

    Model calls use the :class:`BoundGuard` passed to :meth:`process_document` (bound to the
    event's tenant), never a service-wide router (F02-T04).
    """

    def __init__(
        self,
        graph_builder: GraphBuilder,
        canonicalizer: Canonicalizer,
        review_publisher=None,
    ) -> None:
        self._graph = graph_builder
        self._canonicalizer = canonicalizer
        self._review_publisher = review_publisher

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    async def process_document(
        self,
        document_id: uuid.UUID,
        tenant_id: str,
        text: str,
        db: AsyncSession,
        llm: BoundGuard,
    ) -> list[CanonicalEntity]:
        """Run the full entity resolution pipeline for *text*.

        Steps
        -----
        1. NER extraction through the AI guard (raises on model failure — fail closed;
           guard-flagged content is sent to human review, step 7).
        2. For each extracted entity: canonicalise against existing DB records.
           Create a new CanonicalEntity if no match is found.
        3. Upsert all resolved nodes into Neo4j.
        4. Infer and create graph relationships.
        5. Persist EntityMention records.
        6. Publish an EntityResolvedEvent per resolved entity.
        7. Request human review if the guard flagged the content (reason codes only).

        Returns
        -------
        list[CanonicalEntity]
            All entities resolved (or created) for this document.
        """
        if llm.tenant_id != tenant_id:  # the guard must be bound to the event's tenant
            raise ValueError("guard tenant does not match the document tenant")
        logger.info(
            "Processing document for entity resolution",
            document_id=str(document_id),
            tenant_id=tenant_id,
            text_length=len(text),
        )

        # Step 1 — extract entities from text (blocking model call, off the event loop).
        extracted_entities: list[ExtractedEntity] = await asyncio.to_thread(extract_entities, text, llm)

        if not extracted_entities:
            logger.info(
                "No entities extracted from document",
                document_id=str(document_id),
            )
            await self._request_review(llm, document_id)
            return []

        # Step 2 — load existing canonical entities for this tenant.
        existing_result = await db.execute(
            select(CanonicalEntity).where(
                CanonicalEntity.tenant_id == tenant_id,
                CanonicalEntity.status == "active",
            )
        )
        existing_entities: list[CanonicalEntity] = list(
            existing_result.scalars().all()
        )

        resolved: list[CanonicalEntity] = []
        mentions_to_add: list[EntityMention] = []
        embedding_cache: dict = {}  # created per document, so it never spans tenants

        for extracted in extracted_entities:
            canonical, confidence = await self._canonicalizer.canonicalize(
                extracted=extracted,
                existing_entities=existing_entities,
                llm=llm,
                embedding_cache=embedding_cache,
            )

            if canonical is None:
                # Create a new canonical entity.
                canonical = CanonicalEntity(
                    tenant_id=tenant_id,
                    entity_type=extracted.entity_type,
                    canonical_name=extracted.name,
                    aliases=[],
                    metadata_json={},
                    confidence=extracted.confidence,
                    status="active",
                )
                db.add(canonical)
                await db.flush()  # populate canonical.id
                # Add to in-memory working set so subsequent extractions can
                # match against it within the same document pass.
                existing_entities.append(canonical)
                logger.info(
                    "Created new canonical entity",
                    entity_id=str(canonical.id),
                    entity_type=canonical.entity_type,
                )
            else:
                # Update confidence if the new resolution is more confident.
                if confidence > canonical.confidence:
                    canonical.confidence = confidence

                # Merge alias if the raw name is new.
                aliases: list[Any] = list(canonical.aliases or [])
                if extracted.name not in aliases and extracted.name != canonical.canonical_name:
                    aliases.append(extracted.name)
                    canonical.aliases = aliases

            resolved.append(canonical)

            # Build mention record.
            mention = EntityMention(
                tenant_id=tenant_id,
                entity_id=canonical.id,
                document_id=document_id,
                raw_name=extracted.name,
                context_snippet=extracted.context[:500] if extracted.context else "",
                confidence=confidence if confidence > 0.0 else extracted.confidence,
                position_in_doc=0,
            )
            mentions_to_add.append(mention)

        # Step 3 — upsert graph nodes.
        for entity in resolved:
            try:
                node_id = await self._graph.upsert_entity_node(tenant_id, entity)
                entity.neo4j_node_id = node_id
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Failed to upsert Neo4j node",
                    entity_id=str(entity.id),
                    error=str(exc),
                )

        # Step 4 — infer and persist relationships.
        rel_triples = self._graph.infer_relationships(resolved)
        for from_entity, to_entity, rel_type in rel_triples:
            try:
                avg_conf = (from_entity.confidence + to_entity.confidence) / 2.0
                await self._graph.create_relationship(
                    tenant_id=tenant_id,
                    from_entity=from_entity,
                    to_entity=to_entity,
                    rel_type=rel_type,
                    confidence=avg_conf,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Failed to create graph relationship",
                    from_id=str(from_entity.id),
                    to_id=str(to_entity.id),
                    rel_type=rel_type,
                    error=str(exc),
                )

        # Step 5 — persist mention records.
        for mention in mentions_to_add:
            db.add(mention)

        await db.flush()

        # Step 6 — publish EntityResolvedEvent per entity.
        for entity in resolved:
            try:
                event = EntityResolvedEvent(
                    tenant_id=tenant_id,
                    document_id=document_id,
                    entity_id=entity.id,
                    entity_type=entity.entity_type,
                    canonical_name=entity.canonical_name,
                    confidence=entity.confidence,
                )
                kafka_producer.publish(KafkaTopic.ENTITY_RESOLVED, event)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Failed to publish EntityResolvedEvent",
                    entity_id=str(entity.id),
                    error=str(exc),
                )

        # Step 7 — guard-flagged content goes to human review (F02-NR-03).
        await self._request_review(llm, document_id)

        logger.info(
            "Entity resolution complete",
            document_id=str(document_id),
            resolved_count=len(resolved),
        )
        return resolved

    async def _request_review(self, llm: BoundGuard, document_id: uuid.UUID) -> bool:
        return await request_review(llm, entity_type=REVIEW_ENTITY_TYPE, entity_id=document_id,
                                    publish=self._review_publisher)
