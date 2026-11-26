"""Pydantic v2 request / response schemas for the Entity service."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Entity schemas
# ---------------------------------------------------------------------------


class EntityOut(BaseModel):
    """Public representation of a resolved canonical entity."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: str
    entity_type: str
    canonical_name: str
    domain: str | None = None
    aliases: list[Any] = Field(default_factory=list)
    confidence: float
    status: str
    created_at: datetime


class EntityListResponse(BaseModel):
    """Paginated list of canonical entities."""

    items: list[EntityOut]
    total: int


# ---------------------------------------------------------------------------
# Entity mention schemas
# ---------------------------------------------------------------------------


class EntityMentionOut(BaseModel):
    """Public representation of a single entity mention within a document."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: str
    entity_id: uuid.UUID
    document_id: uuid.UUID
    raw_name: str
    context_snippet: str
    confidence: float
    position_in_doc: int
    created_at: datetime


# ---------------------------------------------------------------------------
# Entity detail (entity + its mentions)
# ---------------------------------------------------------------------------


class EntityDetailOut(EntityOut):
    """Canonical entity with its list of source mentions."""

    mentions: list[EntityMentionOut] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Merge request
# ---------------------------------------------------------------------------


class MergeRequest(BaseModel):
    """Request to merge two canonical entities (source → target)."""

    source_id: uuid.UUID = Field(
        ..., description="ID of the entity that will be merged and marked merged_into."
    )
    target_id: uuid.UUID = Field(
        ..., description="ID of the entity that will survive the merge."
    )
    reason: str = Field(..., min_length=1, description="Human-readable reason for the merge.")


# ---------------------------------------------------------------------------
# Graph schemas
# ---------------------------------------------------------------------------


class GraphNeighborOut(BaseModel):
    """A neighbouring entity in the knowledge graph."""

    entity: EntityOut
    relationship: str = Field(..., description="Neo4j relationship type, e.g. FOUNDED.")
    confidence: float = Field(..., ge=0.0, le=1.0)


class GraphPathOut(BaseModel):
    """The shortest path between two entities in the knowledge graph."""

    nodes: list[EntityOut]
    relationships: list[str]
    length: int
