"""Screening service DB models."""
from app.models.startup import Startup
from app.models.scorecard_template import ScorecardTemplate
from app.models.score_result import ScoreResult

__all__ = ["Startup", "ScorecardTemplate", "ScoreResult"]
