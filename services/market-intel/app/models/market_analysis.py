"""SQLAlchemy model for MarketAnalysis."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, false
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class MarketAnalysis(TenantAwareBase):
    """Stores the output of a full market analysis run for a given startup."""

    __tablename__ = "market_analyses"

    # The startup this analysis belongs to (foreign key to the entity/CRM service)
    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        index=True,
    )

    # Market classification
    sector: Mapped[str] = mapped_column(String(255), nullable=False)
    competitor_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    market_size_indicator: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="medium",
        comment="small | medium | large | xlarge",
    )

    # Computed scores (0.0–1.0)
    saturation_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    momentum_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    # Free-text outputs from LLM
    tam_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    # JSON list of {url, title, snippet} dicts
    sources_json: Mapped[list | None] = mapped_column(JSON, nullable=True)

    # When the analysis was performed
    analyzed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    # F02 / F28: AI-guard review state (content-free codes) and whether web search actually
    # ran (ok | no_results | unavailable:no_key | unavailable:error) — "no web data" is never
    # silently presented as "nothing on the web".
    review_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    guard_flags_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list, server_default="[]")
    web_search_status: Mapped[str] = mapped_column(String(32), nullable=False, default="ok", server_default="ok")
