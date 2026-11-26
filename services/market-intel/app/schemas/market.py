"""Pydantic schemas for the Market Intelligence service."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------


class AnalyzeRequest(BaseModel):
    """Body for POST /v1/market/analyze/{startup_id}."""

    startup_name: str = Field(..., min_length=1, max_length=255)
    sector: str = Field(..., min_length=1, max_length=255)
    stage: str = Field(..., description="Funding stage, e.g. seed, series-a, series-b")
    description: str = Field(
        default="",
        description="Short description of the startup for context extraction",
    )


class PeerCompareRequest(BaseModel):
    """Body for POST /v1/market/{startup_id}/peers."""

    funded_companies: list[dict] = Field(
        default_factory=list,
        description="List of funded company dicts from CRM or internal data",
    )


# ---------------------------------------------------------------------------
# Source reference
# ---------------------------------------------------------------------------


class SourceRef(BaseModel):
    url: str
    title: str
    snippet: str = ""


# ---------------------------------------------------------------------------
# Competitor schemas
# ---------------------------------------------------------------------------


class CompetitorRead(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    tenant_id: str
    startup_id: uuid.UUID
    competitor_name: str
    competitor_domain: str | None
    relationship: Literal["direct", "adjacent", "indirect"]
    funding_stage: str | None
    funding_amount_usd: int | None
    description: str | None
    sources_json: list | None
    entity_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime | None


# ---------------------------------------------------------------------------
# MarketAnalysis schemas
# ---------------------------------------------------------------------------


class MarketAnalysisRead(BaseModel):
    # F02 / F28: guard review state and whether web search actually ran
    review_required: bool = False
    guard_flags_json: list[str] = []
    web_search_status: str = "ok"

    model_config = {"from_attributes": True}

    id: uuid.UUID
    tenant_id: str
    startup_id: uuid.UUID
    sector: str
    competitor_count: int
    market_size_indicator: Literal["small", "medium", "large", "xlarge"]
    saturation_score: float
    momentum_score: float
    tam_notes: str | None
    summary: str | None
    sources_json: list | None
    analyzed_at: datetime
    created_at: datetime
    updated_at: datetime | None


# ---------------------------------------------------------------------------
# Trend summary schema
# ---------------------------------------------------------------------------


class TrendSummaryResponse(BaseModel):
    sector: str
    summary: str
    momentum: Literal["positive", "neutral", "negative"]
    key_trends: list[str]
    tam_notes: str | None
    tam_indicators: dict | None


# ---------------------------------------------------------------------------
# Peer comparison schema
# ---------------------------------------------------------------------------


class PeerComparisonResponse(BaseModel):
    startup_id: uuid.UUID
    sector: str
    stage: str
    peers: list[dict]
    comparison_summary: str
    relative_positioning: Literal["ahead", "inline", "behind"]
    key_differentiators: list[str]
