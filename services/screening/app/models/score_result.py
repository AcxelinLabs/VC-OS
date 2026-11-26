"""ScoreResult DB model."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, JSON, String, Text, false
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from shared.models.base import TenantAwareBase


class ScoreResult(TenantAwareBase):
    """
    Stores the output of a scoring run for a given startup against a scorecard template.

    recommendation values: advance | pass | watch
    """

    __tablename__ = "score_results"

    startup_id = Column(
        UUID(as_uuid=True),
        ForeignKey("startups.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scorecard_id = Column(
        UUID(as_uuid=True),
        ForeignKey("scorecard_templates.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    composite_score = Column(Float, nullable=False, default=0.0)
    dimension_scores_json = Column(JSON, nullable=False, default=dict)
    strengths_json = Column(JSON, nullable=False, default=list)
    weaknesses_json = Column(JSON, nullable=False, default=list)
    recommendation = Column(
        String(32),
        nullable=False,
        default="watch",
        # Allowed: advance | pass | watch
    )
    explanation = Column(Text, nullable=True)
    scored_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    # F02-NR-03: set when the AI guardrails flagged this run (injection, leakage, …); the
    # reason codes are content-free. Flagged results are routed to human review.
    review_required = Column(Boolean, nullable=False, default=False, server_default=false())
    guard_flags_json = Column(JSON, nullable=False, default=list, server_default="[]")

    # Relationships
    startup = relationship(
        "Startup",
        back_populates="score_results",
        foreign_keys=[startup_id],
    )
    scorecard = relationship(
        "ScorecardTemplate",
        back_populates="score_results",
        foreign_keys=[scorecard_id],
    )

    def __repr__(self) -> str:
        return (
            f"<ScoreResult id={self.id} startup_id={self.startup_id} "
            f"composite={self.composite_score:.1f} rec={self.recommendation}>"
        )
