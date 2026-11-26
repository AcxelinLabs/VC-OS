"""Hallucination detection via LLM judging.

Given a claim (typically a sentence from an AI-generated answer) and a list
of source chunks retrieved from the knowledge base, this module asks Claude
to determine whether the claim is supported by the sources.

The LLM is instructed to respond with strict JSON so the result is machine-
parsable without additional post-processing heuristics.

Typical usage
-------------
    detector = HallucinationDetector()
    result = detector.check("Revenue grew 40% YoY.", source_chunks=[...])
    if not result.supported:
        logger.warning("hallucination_detected", confidence=result.confidence)
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pydantic import BaseModel, Field

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger

logger = get_logger(__name__)

_SYSTEM_PROMPT = (
    "You are a fact-checking assistant. "
    "Given a claim and a list of source documents, decide whether the claim "
    "is supported by or directly inferable from those sources. "
    "Respond ONLY with valid JSON in this exact format: "
    '{"supported": true, "confidence": 0.95} '
    "where 'supported' is a boolean and 'confidence' is a float in [0.0, 1.0]. "
    "Do NOT include any other text."
)


@dataclass
class HallucinationResult:
    """Result of a single hallucination check."""

    claim: str
    supported: bool
    confidence: float  # 0.0 = definitely hallucinated, 1.0 = definitely supported

    @property
    def is_hallucination(self) -> bool:
        """True when the claim is NOT supported by the sources."""
        return not self.supported


class Verdict(BaseModel):
    """The only shape accepted from the judge model (F02-NR-04)."""

    supported: bool
    confidence: float = Field(ge=0.0, le=1.0)


@dataclass
class HallucinationDetector:
    """Checks individual claims against a set of source chunks.

    ``llm`` is a guard bound to the caller's tenant (F02).
    """

    llm: BoundGuard

    def check(self, claim: str, source_chunks: list[str]) -> HallucinationResult:
        """Judge one claim against the sources through the AI guard.

        No sources → unsupported by rule (nothing can support it). Model failure or invalid
        output twice raises — the old code returned "unsupported, 0.0" and treated any reply
        containing the word "true" as supported (F02-R-04). Claims are never logged (F02-NR-08).
        """
        if not source_chunks:
            return HallucinationResult(claim=claim, supported=False, confidence=0.0)
        untrusted = [self.llm.untrusted(claim, source="model_output", ref="claim")]
        untrusted += [self.llm.untrusted(c, source="document", ref=f"source-{i + 1}")
                      for i, c in enumerate(source_chunks)]
        result = self.llm.for_purpose("eval.hallucination").complete(
            TaskType.ANALYSIS, "Decide whether the 'claim' item is supported by the source items.",
            untrusted=untrusted, system=_SYSTEM_PROMPT, output=Verdict)
        return HallucinationResult(claim=claim, supported=result.data.supported,
                                   confidence=result.data.confidence)

    def check_answer(
        self,
        answer: str,
        source_chunks: list[str],
        split_sentences: bool = True,
    ) -> tuple[float, list[HallucinationResult]]:
        """Check all sentences in *answer* and return (hallucination_rate, details).

        Args:
            answer:           Full answer text from the RAG pipeline.
            source_chunks:    Retrieved source chunks.
            split_sentences:  If True, split answer into sentences and check each.
                              If False, treat the whole answer as one claim.

        Returns:
            Tuple of (hallucination_rate, per_claim_results).
            hallucination_rate is in [0, 1] — fraction of claims that are unsupported.
        """
        if split_sentences:
            # Simple sentence splitter — good enough for evaluation purposes
            claims = [s.strip() for s in re.split(r"(?<=[.!?])\s+", answer) if s.strip()]
        else:
            claims = [answer.strip()]

        if not claims:
            return 0.0, []

        results: list[HallucinationResult] = []
        for claim in claims:
            results.append(self.check(claim, source_chunks))

        hallucinated = sum(1 for r in results if r.is_hallucination)
        rate = hallucinated / len(results)
        return rate, results
