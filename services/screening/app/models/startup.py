"""Startup DB model."""
from __future__ import annotations


from sqlalchemy import Column, String, Text, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from shared.models.base import TenantAwareBase


class Startup(TenantAwareBase):
    """Represents a startup being tracked in the VC-OS pipeline."""

    __tablename__ = "startups"

    name = Column(String(512), nullable=False)
    domain = Column(String(512), nullable=True)
    sector = Column(String(255), nullable=False, default="")
    stage = Column(
        String(64),
        nullable=False,
        default="pre_seed",
        # Allowed: pre_seed | seed | series_a | series_b | growth
    )
    geo = Column(String(255), nullable=False, default="")
    description = Column(Text, nullable=True)
    status = Column(
        String(64),
        nullable=False,
        default="new",
        # Allowed: new | screening | diligence | invested | passed
    )
    metadata_json = Column(JSON, nullable=True, default=dict)
    entity_id = Column(UUID(as_uuid=True), nullable=True)

    # Relationships
    score_results = relationship(
        "ScoreResult",
        back_populates="startup",
        cascade="all, delete-orphan",
        foreign_keys="ScoreResult.startup_id",
    )

    def __repr__(self) -> str:
        return f"<Startup id={self.id} name={self.name!r} status={self.status}>"
