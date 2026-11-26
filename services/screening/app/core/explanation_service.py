"""Explanation service — generates human-readable scoring explanations via the AI guard."""
from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger

logger = get_logger(__name__)


class Explanation(BaseModel):
    strengths: list[str] = Field(max_length=10)
    weaknesses: list[str] = Field(max_length=10)
    recommendation: Literal["advance", "watch", "pass"]
    explanation: str = Field(min_length=1, max_length=4000)


class ExplanationService:
    """Generates strengths, weaknesses, recommendation, and explanation for a scored startup."""

    def generate_explanation(
        self,
        startup_name: str,
        dimension_scores: dict[str, float],
        composite_score: float,
        signals: dict[str, list[str]],
        llm: BoundGuard,
    ) -> tuple[list[str], list[str], str, str]:
        """Produce a structured analysis of a startup's screening result (F02).

        Scores are computed by VC-OS and passed as trusted instructions; the startup name
        and evidence snippets are founder content and go in as untrusted data. The output
        must match :class:`Explanation`; otherwise the guard retries once and raises
        ``GuardOutputInvalid``. There is no rule-based fallback any more: a recommendation
        is a decision and is never invented when the model fails (F02-R-04).
        """
        evidence = []
        for dim, snippets in signals.items():
            for i, snippet in enumerate(snippets[:3]):  # first 3 per dimension keeps the prompt bounded
                evidence.append(llm.untrusted(snippet, source="document", ref=f"{dim}:{i}"))

        instructions = (
            "Analyse this startup's investment screening result.\n"
            f"Dimension scores (computed by VC-OS): {json.dumps(dimension_scores, sort_keys=True)}\n"
            f"Composite score: {composite_score:.1f}/100\n"
            "The startup record and the evidence are in the documents below.\n"
            'Reply with ONLY JSON: {"strengths": [str], "weaknesses": [str], '
            '"recommendation": "advance|watch|pass", "explanation": str}'
        )
        record = llm.untrusted(f"Startup name: {startup_name}", source="record", ref="startup")
        result = llm.for_purpose("screening.explanation").complete(
            TaskType.SCORING, instructions, untrusted=[record, *evidence], output=Explanation,
        )
        data: Explanation = result.data
        return list(data.strengths), list(data.weaknesses), data.recommendation, data.explanation
