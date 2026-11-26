"""Neo4j knowledge-graph builder for the Entity Resolution service.

Maintains a labelled property graph where each CanonicalEntity is a node and
inferred relationships (FOUNDED, RAISED, LED, OPERATES_IN, COMPETES_WITH) are
edges.  All graph operations are tenant-scoped via a ``tenant_id`` property.
"""
from __future__ import annotations

from typing import Any

from neo4j import AsyncGraphDatabase, AsyncDriver

from app.models.entity import CanonicalEntity
from shared.utils.logging import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Relationship type inference table
# (from_type, to_type) -> relationship_label
# ---------------------------------------------------------------------------
_REL_MATRIX: dict[tuple[str, str], str] = {
    ("founder", "startup"): "FOUNDED",
    ("startup", "round"): "RAISED",
    ("investor", "round"): "LED",
    ("startup", "sector"): "OPERATES_IN",
    ("startup", "competitor"): "COMPETES_WITH",
    # Symmetric variants
    ("startup", "founder"): "FOUNDED",
    ("round", "startup"): "RAISED",
    ("round", "investor"): "LED",
    ("sector", "startup"): "OPERATES_IN",
    ("competitor", "startup"): "COMPETES_WITH",
}


class GraphBuilder:
    """Async Neo4j graph builder.

    Parameters
    ----------
    uri:
        Bolt or Neo4j URI, e.g. ``bolt://neo4j:7687``.
    user:
        Neo4j username.
    password:
        Neo4j password.
    """

    def __init__(self, uri: str, user: str, password: str) -> None:
        self._driver: AsyncDriver = AsyncGraphDatabase.driver(
            uri, auth=(user, password)
        )

    # ------------------------------------------------------------------
    # Node upsert
    # ------------------------------------------------------------------

    async def upsert_entity_node(
        self, tenant_id: str, entity: CanonicalEntity
    ) -> str:
        """Create or update a Neo4j node for *entity*.

        Uses MERGE on ``(tenant_id, canonical_id)`` so the operation is
        idempotent.  Returns the internal Neo4j node element-id (string).
        """
        cypher = (
            "MERGE (e:Entity {tenant_id: $tenant_id, canonical_id: $canonical_id}) "
            "SET e.entity_type = $entity_type, "
            "    e.canonical_name = $canonical_name, "
            "    e.domain = $domain, "
            "    e.confidence = $confidence, "
            "    e.status = $status "
            "RETURN elementId(e) AS node_id"
        )
        params: dict[str, Any] = {
            "tenant_id": tenant_id,
            "canonical_id": str(entity.id),
            "entity_type": entity.entity_type,
            "canonical_name": entity.canonical_name,
            "domain": entity.domain or "",
            "confidence": entity.confidence,
            "status": entity.status,
        }

        async with self._driver.session() as session:
            result = await session.run(cypher, **params)
            record = await result.single()
            if record is None:
                raise RuntimeError(
                    f"Neo4j MERGE returned no record for entity {entity.id}"
                )
            node_id: str = record["node_id"]

        logger.debug(
            "Upserted Neo4j node",
            canonical_id=str(entity.id),
            neo4j_node_id=node_id,
        )
        return node_id

    # ------------------------------------------------------------------
    # Relationship creation
    # ------------------------------------------------------------------

    async def create_relationship(
        self,
        tenant_id: str,
        from_entity: CanonicalEntity,
        to_entity: CanonicalEntity,
        rel_type: str,
        confidence: float,
    ) -> None:
        """Create or update a directed relationship between two entity nodes.

        Uses MERGE to ensure idempotency.  The ``confidence`` and
        ``rel_type`` are stored as relationship properties.
        """
        cypher = (
            "MATCH (a:Entity {tenant_id: $tenant_id, canonical_id: $from_id}) "
            "MATCH (b:Entity {tenant_id: $tenant_id, canonical_id: $to_id}) "
            f"MERGE (a)-[r:{rel_type}]->(b) "
            "SET r.confidence = $confidence, r.rel_type = $rel_type "
            "RETURN r"
        )
        params: dict[str, Any] = {
            "tenant_id": tenant_id,
            "from_id": str(from_entity.id),
            "to_id": str(to_entity.id),
            "confidence": confidence,
            "rel_type": rel_type,
        }

        async with self._driver.session() as session:
            await session.run(cypher, **params)

        logger.debug(
            "Created/merged relationship",
            from_id=str(from_entity.id),
            to_id=str(to_entity.id),
            rel_type=rel_type,
        )

    # ------------------------------------------------------------------
    # Relationship inference
    # ------------------------------------------------------------------

    def infer_relationships(
        self, entities: list[CanonicalEntity]
    ) -> list[tuple[CanonicalEntity, CanonicalEntity, str]]:
        """Infer pairwise relationships from entity type combinations.

        Iterates all entity pairs and returns those where a known
        (from_type, to_type) combination exists in ``_REL_MATRIX``.

        Returns
        -------
        list of (from_entity, to_entity, rel_type)
        """
        rels: list[tuple[CanonicalEntity, CanonicalEntity, str]] = []
        for i, e1 in enumerate(entities):
            for e2 in entities[i + 1 :]:
                key = (e1.entity_type, e2.entity_type)
                if key in _REL_MATRIX:
                    rels.append((e1, e2, _REL_MATRIX[key]))
                else:
                    rev_key = (e2.entity_type, e1.entity_type)
                    if rev_key in _REL_MATRIX:
                        rels.append((e2, e1, _REL_MATRIX[rev_key]))
        return rels

    # ------------------------------------------------------------------
    # Graph query helpers
    # ------------------------------------------------------------------

    async def get_neighbors(
        self, tenant_id: str, canonical_id: str
    ) -> list[dict[str, Any]]:
        """Return immediate neighbours of *canonical_id* in the graph.

        Each result dict contains ``canonical_id``, ``entity_type``,
        ``canonical_name``, ``rel_type``, and ``confidence``.
        """
        cypher = (
            "MATCH (a:Entity {tenant_id: $tenant_id, canonical_id: $canonical_id})"
            "-[r]-(b:Entity {tenant_id: $tenant_id}) "
            "RETURN b.canonical_id AS canonical_id, "
            "       b.entity_type AS entity_type, "
            "       b.canonical_name AS canonical_name, "
            "       type(r) AS rel_type, "
            "       coalesce(r.confidence, 0.0) AS confidence"
        )
        async with self._driver.session() as session:
            result = await session.run(
                cypher,
                tenant_id=tenant_id,
                canonical_id=canonical_id,
            )
            records = await result.data()
        return records

    async def get_shortest_path(
        self, tenant_id: str, from_id: str, to_id: str
    ) -> list[dict[str, Any]]:
        """Return the shortest path between two entity nodes.

        Returns a list of node dicts along the path (including endpoints).
        Returns an empty list when no path exists.
        """
        cypher = (
            "MATCH path = shortestPath("
            "  (a:Entity {tenant_id: $tenant_id, canonical_id: $from_id})"
            "  -[*]-(b:Entity {tenant_id: $tenant_id, canonical_id: $to_id})"
            ") "
            "UNWIND nodes(path) AS n "
            "RETURN n.canonical_id AS canonical_id, "
            "       n.entity_type AS entity_type, "
            "       n.canonical_name AS canonical_name, "
            "       n.confidence AS confidence, "
            "       n.status AS status"
        )
        async with self._driver.session() as session:
            result = await session.run(
                cypher,
                tenant_id=tenant_id,
                from_id=from_id,
                to_id=to_id,
            )
            records = await result.data()
        return records

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def delete_entity_nodes(self, tenant_id: str, canonical_ids: list[str]) -> int:
        """Delete the tenant's entity nodes (and their relationships) for ``canonical_ids``
        (entities left without any mention after a document deletion, F29-NR-16)."""
        if not canonical_ids:
            return 0
        async with self._driver.session() as session:
            result = await session.run(
                "MATCH (e:Entity {tenant_id: $tenant_id}) WHERE e.canonical_id IN $ids "
                "DETACH DELETE e RETURN count(*) AS c", tenant_id=tenant_id, ids=canonical_ids)
            record = await result.single()
        return int(record["c"]) if record else 0

    async def close(self) -> None:
        """Close the underlying Neo4j driver and release connections."""
        await self._driver.close()
        logger.info("Neo4j GraphBuilder driver closed")
