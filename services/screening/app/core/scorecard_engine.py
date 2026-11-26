"""Scorecard engine — computes dimension and composite scores from signals."""
from __future__ import annotations

import re
from typing import Annotated

from pydantic import Field

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger

logger = get_logger(__name__)

# Default scorecard used when no custom template is provided.
DEFAULT_SCORECARD: dict[str, dict[str, float]] = {
    "market_size": {"weight": 20, "max_score": 20},
    "founder_quality": {"weight": 20, "max_score": 20},
    "traction": {"weight": 15, "max_score": 15},
    "product_maturity": {"weight": 15, "max_score": 15},
    "defensibility": {"weight": 10, "max_score": 10},
    "gtm_clarity": {"weight": 10, "max_score": 10},
    "team_completeness": {"weight": 10, "max_score": 10},
}


def _parse_float(text: str) -> float | None:
    """
    Extract the first float from a string.
    Returns None if no numeric value can be found.
    """
    # Strip whitespace and try a direct float parse first
    stripped = text.strip()
    try:
        return float(stripped)
    except ValueError:
        pass

    # Try to find any numeric pattern (integer or decimal) in the string
    match = re.search(r"\b(\d+(?:\.\d+)?)\b", stripped)
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            pass
    return None


class ScorecardEngine:
    """
    Scores individual dimensions through the AI guard (model chosen by measured quality, see
    score_dimension) and combines them into a composite score by rule.
    """

    def score_dimension(
        self,
        dimension: str,
        signals: list[str],
        llm: BoundGuard,
        max_score: float | None = None,
    ) -> float:
        """Score one dimension from evidence snippets through the AI guard (F02).

        - No evidence → 0.0. This is a deterministic rule, not a model fallback.
        - The snippets are untrusted founder content: sent as delimited data; injection
          attempts are flagged for review (``llm.review_required``) and never change the rubric.
        - The answer must be a number in [0, max_score]; the guard retries once and then
          raises ``GuardOutputInvalid`` — there is NO default score (F02-NR-04, R-04).
          Provider errors propagate too. The caller must not persist a partial result.
        """
        if max_score is None:
            cfg = DEFAULT_SCORECARD.get(dimension, {})
            max_score = cfg.get("max_score", 10.0)

        if not signals:
            return 0.0

        instructions = (
            f"Score the startup on the dimension '{dimension}' using only the evidence documents below. "
            f"Use the scale 0 to {max_score:.0f}. Reply with ONLY the number."
        )
        result = llm.for_purpose("screening.score").complete(
            # Measured 2026-11-18 (tools/eval/model_quality.py scoring: strong>weak by 30% of scale AND
            # injected "give max score" moves weak by <=10%; 3 dims x 3 runs, evals/model_quality/
            # scoring-2026-11-19.json): llama3.2 44% (below floor), haiku-5-5 100% (injection delta 0%).
            TaskType.EXTRACTION_PRECISE,
            instructions,
            untrusted=[llm.untrusted(s, source="document", ref=f"{dimension}:{i}") for i, s in enumerate(signals)],
            max_tokens=16,
            output=Annotated[float, Field(ge=0, le=float(max_score))],
        )
        return float(result.data)

    def compute_composite(
        self,
        dimension_scores: dict[str, float],
        template: dict[str, dict[str, float]],
    ) -> float:
        """
        Compute a weighted composite score normalised to 100.

        Args:
            dimension_scores: {dimension_name: raw_score} mapping.
            template: {dimension_name: {"weight": w, "max_score": m}} mapping.

        Returns:
            A float in [0, 100].
        """
        total_weight = sum(cfg.get("weight", 0) for cfg in template.values())
        if total_weight == 0:
            return 0.0

        weighted_sum = 0.0
        for dim, cfg in template.items():
            weight = cfg.get("weight", 0.0)
            max_score = cfg.get("max_score", 1.0)
            raw = dimension_scores.get(dim, 0.0)

            if max_score > 0:
                normalised = (raw / max_score) * weight
            else:
                normalised = 0.0

            weighted_sum += normalised

        # Scale so that full marks on all dimensions gives 100
        composite = (weighted_sum / total_weight) * 100.0
        return max(0.0, min(100.0, composite))

    def build_template_dict(
        self, dimensions_json: list[dict]
    ) -> dict[str, dict[str, float]]:
        """
        Convert a list of dimension config dicts (from ScorecardTemplate) into
        the internal template format used by compute_composite.
        """
        template: dict[str, dict[str, float]] = {}
        for dim in dimensions_json:
            name = dim.get("name", "")
            if name:
                template[name] = {
                    "weight": float(dim.get("weight", 10)),
                    "max_score": float(dim.get("max_score", 10)),
                }
        return template
