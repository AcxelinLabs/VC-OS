"""FastAPI router for the Entity Resolution service.

All endpoints are tenant-scoped (derived from the JWT ``tenant_id`` claim) and
require a valid bearer token.  Merge operations require the ``partner`` or
``admin`` role.
"""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.entity import CanonicalEntity, EntityMention
from app.schemas.entity import (
    EntityDetailOut,
    EntityListResponse,
    EntityMentionOut,
    EntityOut,
    GraphNeighborOut,
    GraphPathOut,
    MergeRequest,
)
from shared.auth.middleware import CurrentUser, get_current_user, require_roles
from shared.db.session import get_tenant_db
from shared.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Helper: access graph_builder stored on app.state (set in main.py lifespan)
# ---------------------------------------------------------------------------


def _graph(request: Request):
    return request.app.state.graph_builder


# ---------------------------------------------------------------------------
# GET /v1/entities
# ---------------------------------------------------------------------------


@router.get("/v1/entities", response_model=EntityListResponse)
async def list_entities(
    entity_type: str | None = Query(default=None, alias="type"),
    q: str | None = Query(default=None, description="Search canonical_name (case-insensitive)"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: Annotated[CurrentUser, Depends(get_current_user)] = None,
    db: AsyncSession = Depends(get_tenant_db),
) -> EntityListResponse:
    """List canonical entities for the current tenant with optional filters."""
    stmt = select(CanonicalEntity).where(
        CanonicalEntity.tenant_id == current_user.tenant_id,
        CanonicalEntity.status == "active",
    )
    if entity_type:
        stmt = stmt.where(CanonicalEntity.entity_type == entity_type)
    if q:
        stmt = stmt.where(
            CanonicalEntity.canonical_name.ilike(f"%{q}%")
        )

    # Total count.
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total: int = (await db.execute(count_stmt)).scalar_one()

    # Paginated results.
    offset = (page - 1) * page_size
    stmt = stmt.order_by(CanonicalEntity.canonical_name).offset(offset).limit(page_size)
    rows = (await db.execute(stmt)).scalars().all()

    return EntityListResponse(
        items=[EntityOut.model_validate(r) for r in rows],
        total=total,
    )


# ---------------------------------------------------------------------------
# GET /v1/entities/{id}
# ---------------------------------------------------------------------------


@router.get("/v1/entities/{entity_id}", response_model=EntityDetailOut)
async def get_entity(
    entity_id: uuid.UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)] = None,
    db: AsyncSession = Depends(get_tenant_db),
) -> EntityDetailOut:
    """Return a canonical entity with all its source mentions."""
    result = await db.execute(
        select(CanonicalEntity)
        # F01-T14: the relationship load is tenant-filtered too (defence in depth with RLS) —
        # a mention row of another tenant pointing at this entity must never be returned.
        .options(selectinload(CanonicalEntity.mentions.and_(EntityMention.tenant_id == current_user.tenant_id)))
        .where(
            CanonicalEntity.id == entity_id,
            CanonicalEntity.tenant_id == current_user.tenant_id,
        )
    )
    entity: CanonicalEntity | None = result.scalar_one_or_none()
    if entity is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity {entity_id} not found",
        )

    return EntityDetailOut(
        **EntityOut.model_validate(entity).model_dump(),
        mentions=[EntityMentionOut.model_validate(m) for m in entity.mentions],
    )


# ---------------------------------------------------------------------------
# POST /v1/entities/merge
# ---------------------------------------------------------------------------


@router.post(
    "/v1/entities/merge",
    response_model=EntityOut,
    dependencies=[Depends(require_roles("partner", "admin"))],
)
async def merge_entities(
    request: Request,
    payload: MergeRequest,
    current_user: Annotated[CurrentUser, Depends(get_current_user)] = None,
    db: AsyncSession = Depends(get_tenant_db),
) -> EntityOut:
    """Merge *source* entity into *target* entity.

    The source entity's status is set to ``merged_into`` and its
    ``merged_into_id`` is pointed at the target.  All of the source's
    mentions are re-assigned to the target.
    """
    if payload.source_id == payload.target_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="source_id and target_id must be different",
        )

    result = await db.execute(
        select(CanonicalEntity).where(
            CanonicalEntity.id.in_([payload.source_id, payload.target_id]),
            CanonicalEntity.tenant_id == current_user.tenant_id,
        )
    )
    entities = {e.id: e for e in result.scalars().all()}

    source = entities.get(payload.source_id)
    target = entities.get(payload.target_id)

    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source entity {payload.source_id} not found",
        )
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Target entity {payload.target_id} not found",
        )

    # Re-assign mentions from source → target.
    mentions_result = await db.execute(
        select(EntityMention).where(
            EntityMention.entity_id == source.id,
            EntityMention.tenant_id == current_user.tenant_id,  # F01-T14 finding 6
        )
    )
    for mention in mentions_result.scalars().all():
        mention.entity_id = target.id

    # Merge aliases.
    source_aliases: list = list(source.aliases or [])
    target_aliases: list = list(target.aliases or [])
    merged_aliases = list(
        {a for a in (source_aliases + target_aliases + [source.canonical_name])}
        - {target.canonical_name}
    )
    target.aliases = merged_aliases

    # Soft-delete source.
    source.status = "merged_into"
    source.merged_into_id = target.id

    await db.flush()

    logger.info(
        "Entities merged",
        source_id=str(source.id),
        target_id=str(target.id),
        reason=payload.reason,
        actor=current_user.sub,
    )

    return EntityOut.model_validate(target)


# ---------------------------------------------------------------------------
# GET /v1/graph/neighbors/{id}
# ---------------------------------------------------------------------------


@router.get("/v1/graph/neighbors/{entity_id}", response_model=list[GraphNeighborOut])
async def get_graph_neighbors(
    entity_id: uuid.UUID,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(get_current_user)] = None,
    db: AsyncSession = Depends(get_tenant_db),
) -> list[GraphNeighborOut]:
    """Return the immediate graph neighbours of *entity_id*."""
    # Verify entity exists and belongs to tenant.
    result = await db.execute(
        select(CanonicalEntity).where(
            CanonicalEntity.id == entity_id,
            CanonicalEntity.tenant_id == current_user.tenant_id,
        )
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity {entity_id} not found",
        )

    graph_builder = _graph(request)
    neighbours = await graph_builder.get_neighbors(
        tenant_id=current_user.tenant_id,
        canonical_id=str(entity_id),
    )

    # Enrich with DB data so we can populate EntityOut.
    canonical_ids = [n["canonical_id"] for n in neighbours]
    if not canonical_ids:
        return []

    entities_result = await db.execute(
        select(CanonicalEntity).where(
            CanonicalEntity.id.in_(
                [uuid.UUID(cid) for cid in canonical_ids]
            ),
            CanonicalEntity.tenant_id == current_user.tenant_id,
        )
    )
    entity_map = {str(e.id): e for e in entities_result.scalars().all()}

    out: list[GraphNeighborOut] = []
    for n in neighbours:
        cid = n["canonical_id"]
        entity_row = entity_map.get(cid)
        if entity_row is None:
            continue
        out.append(
            GraphNeighborOut(
                entity=EntityOut.model_validate(entity_row),
                relationship=n["rel_type"],
                confidence=float(n.get("confidence", 0.0)),
            )
        )
    return out


# ---------------------------------------------------------------------------
# GET /v1/graph/path
# ---------------------------------------------------------------------------


@router.get("/v1/graph/path", response_model=GraphPathOut)
async def get_graph_path(
    from_id: uuid.UUID = Query(...),
    to_id: uuid.UUID = Query(...),
    request: Request = None,
    current_user: Annotated[CurrentUser, Depends(get_current_user)] = None,
    db: AsyncSession = Depends(get_tenant_db),
) -> GraphPathOut:
    """Return the shortest path between two entities in the knowledge graph."""
    # Verify both entities exist for tenant.
    result = await db.execute(
        select(CanonicalEntity).where(
            CanonicalEntity.id.in_([from_id, to_id]),
            CanonicalEntity.tenant_id == current_user.tenant_id,
        )
    )
    found = {e.id: e for e in result.scalars().all()}
    if from_id not in found:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity {from_id} not found",
        )
    if to_id not in found:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity {to_id} not found",
        )

    graph_builder = _graph(request)
    path_nodes = await graph_builder.get_shortest_path(
        tenant_id=current_user.tenant_id,
        from_id=str(from_id),
        to_id=str(to_id),
    )

    if not path_nodes:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No path found between the two entities",
        )

    # Fetch DB records for path nodes.
    path_canonical_ids = [n["canonical_id"] for n in path_nodes]
    entities_result = await db.execute(
        select(CanonicalEntity).where(
            CanonicalEntity.id.in_(
                [uuid.UUID(cid) for cid in path_canonical_ids]
            ),
            CanonicalEntity.tenant_id == current_user.tenant_id,
        )
    )
    entity_map = {str(e.id): e for e in entities_result.scalars().all()}

    node_outs: list[EntityOut] = []
    for n in path_nodes:
        entity_row = entity_map.get(n["canonical_id"])
        if entity_row:
            node_outs.append(EntityOut.model_validate(entity_row))

    return GraphPathOut(
        nodes=node_outs,
        relationships=[],  # Path relationship types from Neo4j shortestPath
        length=max(0, len(node_outs) - 1),
    )
