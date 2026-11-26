"""Pydantic schemas for the Screening service API."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Startup schemas
# ---------------------------------------------------------------------------

class StartupCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=512)
    domain: Optional[str] = Field(None, max_length=512)
    sector: str = Field(..., min_length=1, max_length=255)
    stage: str = Field(
        ...,
        description="One of: pre_seed | seed | series_a | series_b | growth",
    )
    geo: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    entity_id: Optional[uuid.UUID] = None


class StartupRead(BaseModel):
    id: uuid.UUID
    tenant_id: str
    name: str
    domain: Optional[str] = None
    sector: str
    stage: str
    geo: str
    description: Optional[str] = None
    status: str
    metadata_json: Optional[dict[str, Any]] = None
    entity_id: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class StartupListResponse(BaseModel):
    items: list[StartupRead]
    total: int
    page: int
    page_size: int


class StartupUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=512)
    domain: Optional[str] = Field(None, max_length=512)
    sector: Optional[str] = None
    stage: Optional[str] = None
    geo: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    metadata_json: Optional[dict[str, Any]] = None
    entity_id: Optional[uuid.UUID] = None


# ---------------------------------------------------------------------------
# Scorecard template schemas
# ---------------------------------------------------------------------------

class DimensionConfig(BaseModel):
    name: str
    weight: float = Field(..., gt=0)
    max_score: float = Field(..., gt=0)
    description: str = ""


class ThesisFilters(BaseModel):
    sectors: list[str] = Field(default_factory=list)
    stages: list[str] = Field(default_factory=list)
    geos: list[str] = Field(default_factory=list)


class ScorecardTemplateCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=512)
    is_default: bool = False
    dimensions_json: list[DimensionConfig] = Field(default_factory=list)
    thesis_filters_json: ThesisFilters = Field(default_factory=ThesisFilters)


class ScorecardTemplateRead(BaseModel):
    id: uuid.UUID
    tenant_id: str
    name: str
    is_default: bool
    dimensions_json: list[dict[str, Any]]
    thesis_filters_json: dict[str, Any]
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ScorecardTemplateListResponse(BaseModel):
    items: list[ScorecardTemplateRead]
    total: int


# ---------------------------------------------------------------------------
# Score result schemas
# ---------------------------------------------------------------------------

class ScoreResultRead(BaseModel):
    id: uuid.UUID
    tenant_id: str
    startup_id: uuid.UUID
    scorecard_id: uuid.UUID
    composite_score: float
    dimension_scores_json: dict[str, float]
    strengths_json: list[str]
    weaknesses_json: list[str]
    recommendation: str
    explanation: Optional[str] = None
    scored_at: datetime
    created_at: datetime
    updated_at: Optional[datetime] = None
    # F02: AI-guard review state (content-free reason codes)
    review_required: bool = False
    guard_flags_json: list[str] = []

    model_config = {"from_attributes": True}


class ScoreRequest(BaseModel):
    """Body for POST /v1/startups/{id}/score."""

    scorecard_id: Optional[uuid.UUID] = Field(
        None,
        description="Use a specific scorecard template. Defaults to tenant default.",
    )
    # auth_token was removed (F02-T10): downstream calls forward the caller's verified
    # Authorization header; a token supplied in the body is never used.
    model_config = {"extra": "forbid"}


class RankedStartup(BaseModel):
    startup: StartupRead
    latest_score: Optional[ScoreResultRead] = None
    composite_score: float = 0.0
    recommendation: str = "watch"
