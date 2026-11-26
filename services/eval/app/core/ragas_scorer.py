"""RAGAS-style evaluation scorer.

Implements four retrieval / answer quality metrics:

    retrieval_precision  — fraction of retrieved chunks that are relevant
    retrieval_recall     — fraction of relevant chunks that were retrieved
    faithfulness         — LLM-judged: does the answer only use info from context?
    answer_relevance     — LLM-judged: does the answer address the question?

The first two are computed deterministically using set-intersection on
normalised chunk strings.  The latter two are judged by Claude through the AI guard
(BoundGuard, schema-validated, fail closed).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pydantic import BaseModel, Field

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Data containers
# ---------------------------------------------------------------------------


@dataclass
class RAGASScores:
    """Aggregate RAGAS scores for a single question."""

    retrieval_precision: float = 0.0
    retrieval_recall: float = 0.0
    faithfulness: float = 0.0
    answer_relevance: float = 0.0

    def as_dict(self) -> dict[str, float]:
        return {
            "retrieval_precision": self.retrieval_precision,
            "retrieval_recall": self.retrieval_recall,
            "faithfulness": self.faithfulness,
            "answer_relevance": self.answer_relevance,
        }


@dataclass
class QuestionScoringInput:
    """All data needed to score one Q&A pair."""

    question: str
    ground_truth: str
    # Chunks that *should* be retrieved (from the golden dataset)
    relevant_contexts: list[str]
    # Chunks that *were* actually retrieved by the RAG pipeline
    retrieved_contexts: list[str]
    # The answer produced by the RAG pipeline
    answer: str


# ---------------------------------------------------------------------------
# Deterministic retrieval metrics
# ---------------------------------------------------------------------------


def _normalise(text: str) -> str:
    """Lowercase, collapse whitespace, strip punctuation for fuzzy matching."""
    text = text.lower().strip()
    text = re.sub(r"\s+", " ", text)
    return text


def _chunk_is_relevant(chunk: str, relevant_pool: list[str], threshold: float = 0.6) -> bool:
    """Return True if *chunk* overlaps sufficiently with any relevant context.

    Uses a simple token-Jaccard similarity to avoid exact-match brittleness
    while remaining deterministic and dependency-free.
    """
    norm_chunk = _normalise(chunk)
    tokens_chunk = set(norm_chunk.split())
    if not tokens_chunk:
        return False
    for rel in relevant_pool:
        tokens_rel = set(_normalise(rel).split())
        if not tokens_rel:
            continue
        intersection = tokens_chunk & tokens_rel
        union = tokens_chunk | tokens_rel
        jaccard = len(intersection) / len(union) if union else 0.0
        if jaccard >= threshold:
            return True
    return False


def compute_retrieval_precision(
    retrieved_contexts: list[str],
    relevant_contexts: list[str],
) -> float:
    """Fraction of retrieved chunks that are relevant.

    Returns 1.0 when nothing was retrieved (vacuously precise) — callers
    should treat an empty retrieval set as a recall failure instead.
    """
    if not retrieved_contexts:
        return 1.0
    relevant_hits = sum(
        1
        for chunk in retrieved_contexts
        if _chunk_is_relevant(chunk, relevant_contexts)
    )
    return relevant_hits / len(retrieved_contexts)


def compute_retrieval_recall(
    retrieved_contexts: list[str],
    relevant_contexts: list[str],
) -> float:
    """Fraction of relevant chunks that were retrieved.

    Returns 1.0 when there are no relevant contexts (nothing to recall).
    """
    if not relevant_contexts:
        return 1.0
    covered = sum(
        1
        for rel in relevant_contexts
        if _chunk_is_relevant(rel, retrieved_contexts)
    )
    return covered / len(relevant_contexts)


# ---------------------------------------------------------------------------
# LLM-judged metrics
# ---------------------------------------------------------------------------

_FAITHFULNESS_SYSTEM = (
    "You are a strict evaluator. Given an answer and a list of source contexts, "
    "determine whether every factual claim in the answer is supported by or "
    "directly inferable from the provided contexts. "
    "Respond ONLY with valid JSON: {\"score\": <float 0.0-1.0>} "
    "where 1.0 = fully grounded, 0.0 = completely unsupported."
)

_ANSWER_RELEVANCE_SYSTEM = (
    "You are a strict evaluator. Given a question and an answer, "
    "determine how well the answer addresses the question. "
    "Respond ONLY with valid JSON: {\"score\": <float 0.0-1.0>} "
    "where 1.0 = perfectly relevant, 0.0 = completely off-topic."
)


class JudgeScore(BaseModel):
    """The only shape accepted from the judge model (F02-NR-04)."""

    score: float = Field(ge=0.0, le=1.0)


def compute_faithfulness(answer: str, contexts: list[str], llm: BoundGuard) -> float:
    """LLM-judged faithfulness in [0, 1] through the AI guard.

    Raises on model failure or invalid output twice — never a default 0.0 (F02-R-04): a made-up
    score would silently drag the run's averages down.
    """
    untrusted = [llm.untrusted(answer, source="model_output", ref="answer")]
    untrusted += [llm.untrusted(c, source="document", ref=f"context-{i}") for i, c in enumerate(contexts)]
    if not contexts:
        untrusted.append(llm.untrusted("(no context provided)", source="record", ref="context-none"))
    result = llm.for_purpose("eval.faithfulness").complete(
        TaskType.ANALYSIS, "Judge the faithfulness of the 'answer' item against the context items.",
        untrusted=untrusted, system=_FAITHFULNESS_SYSTEM, output=JudgeScore)
    return result.data.score


def compute_answer_relevance(question: str, answer: str, llm: BoundGuard) -> float:
    """LLM-judged answer relevance in [0, 1] through the AI guard (raises on failure)."""
    result = llm.for_purpose("eval.answer_relevance").complete(
        TaskType.ANALYSIS, "Judge how well the 'answer' item addresses the 'question' item.",
        untrusted=[llm.untrusted(question, source="user", ref="question"),
                   llm.untrusted(answer, source="model_output", ref="answer")],
        system=_ANSWER_RELEVANCE_SYSTEM, output=JudgeScore)
    return result.data.score


# ---------------------------------------------------------------------------
# High-level scorer
# ---------------------------------------------------------------------------


@dataclass
class RAGASScorer:
    """Compute all four RAGAS metrics for a single Q&A pair.

    ``llm`` is a guard bound to the caller's tenant (F02).
    """

    llm: BoundGuard

    def score(self, item: QuestionScoringInput) -> RAGASScores:
        precision = compute_retrieval_precision(
            item.retrieved_contexts, item.relevant_contexts
        )
        recall = compute_retrieval_recall(
            item.retrieved_contexts, item.relevant_contexts
        )
        faithfulness = compute_faithfulness(item.answer, item.retrieved_contexts, self.llm)
        relevance = compute_answer_relevance(item.question, item.answer, self.llm)

        logger.debug(
            "ragas_scores",
            precision=precision,
            recall=recall,
            faithfulness=faithfulness,
            answer_relevance=relevance,
        )
        return RAGASScores(
            retrieval_precision=precision,
            retrieval_recall=recall,
            faithfulness=faithfulness,
            answer_relevance=relevance,
        )

    def score_dataset(
        self, items: list[QuestionScoringInput]
    ) -> tuple[RAGASScores, list[dict]]:
        """Score a list of items and return (mean_scores, per_item_detail)."""
        if not items:
            return RAGASScores(), []

        per_item: list[dict] = []
        totals = RAGASScores()

        for item in items:
            scores = self.score(item)
            per_item.append(
                {
                    "question": item.question,
                    "answer": item.answer,
                    **scores.as_dict(),
                }
            )
            totals.retrieval_precision += scores.retrieval_precision
            totals.retrieval_recall += scores.retrieval_recall
            totals.faithfulness += scores.faithfulness
            totals.answer_relevance += scores.answer_relevance

        n = len(items)
        mean = RAGASScores(
            retrieval_precision=totals.retrieval_precision / n,
            retrieval_recall=totals.retrieval_recall / n,
            faithfulness=totals.faithfulness / n,
            answer_relevance=totals.answer_relevance / n,
        )
        return mean, per_item
