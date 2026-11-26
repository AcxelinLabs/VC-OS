"""ScorecardTemplate DB model."""
from __future__ import annotations

from sqlalchemy import Boolean, Column, JSON, String
from sqlalchemy.orm import relationship

from shared.models.base import TenantAwareBase


class ScorecardTemplate(TenantAwareBase):
    """
    A scoring template that defines dimensions and thesis filters for a fund.

    dimensions_json structure:
        [
            {
                "name": "market_size",
                "weight": 20,
                "max_score": 20,
                "description": "Total addressable market opportunity"
            },
            ...
        ]

    thesis_filters_json structure:
        {
            "sectors": ["fintech", "healthtech"],  # [] = allow all
            "stages": ["seed", "series_a"],          # [] = allow all
            "geos": ["US", "EU"]                     # [] = allow all
        }
    """

    __tablename__ = "scorecard_templates"

    name = Column(String(512), nullable=False)
    is_default = Column(Boolean, nullable=False, default=False)
    dimensions_json = Column(JSON, nullable=False, default=list)
    thesis_filters_json = Column(
        JSON,
        nullable=False,
        default=lambda: {"sectors": [], "stages": [], "geos": []},
    )

    # Relationships
    score_results = relationship(
        "ScoreResult",
        back_populates="scorecard",
        cascade="all, delete-orphan",
        foreign_keys="ScoreResult.scorecard_id",
    )

    def __repr__(self) -> str:
        return f"<ScorecardTemplate id={self.id} name={self.name!r} is_default={self.is_default}>"
