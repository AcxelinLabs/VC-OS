"""SQLAlchemy model for Competitor."""
from __future__ import annotations

import uuid

from sqlalchemy import BigInteger, String, Text
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class Competitor(TenantAwareBase):
    """A competitor identified for a given startup during market analysis."""

    __tablename__ = "competitors"

    # The startup being analyzed
    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        index=True,
    )

    competitor_name: Mapped[str] = mapped_column(String(255), nullable=False)
    competitor_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Competitive relationship to the startup
    relationship: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="direct",
        comment="direct | adjacent | indirect",
    )

    # Funding metadata (optional, populated when available from web sources)
    funding_stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    funding_amount_usd: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    # LLM-generated description of the competitor
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # JSON list of source URLs/snippets that mention this competitor
    sources_json: Mapped[list | None] = mapped_column(JSON, nullable=True)

    # Optional link to the entity service graph node
    entity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
