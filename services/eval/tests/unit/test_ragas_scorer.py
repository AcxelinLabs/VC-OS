"""Unit tests for RAGAS scorer metrics.

Retrieval metrics are pure functions; LLM judges are tested LIVE (rule R-EV-08).
"""

from __future__ import annotations

import pytest

from app.core.ragas_scorer import (
    RAGASScorer,
    QuestionScoringInput,
    compute_retrieval_precision,
    compute_retrieval_recall,
    compute_faithfulness,
    compute_answer_relevance,
)
from shared.llm.client import TaskType
from shared.llm.guard import GuardOutputInvalid
from shared.testing_guard import make_guard
from shared.testing_live import live_guard, require_live


# ---------------------------------------------------------------------------
# Retrieval precision
# ---------------------------------------------------------------------------


def test_retrieval_precision_all_relevant_returns_1():
    """When all retrieved chunks appear in the relevant pool, precision is 1.0."""
    relevant = [
        "Revenue in Q3 was $10M driven by enterprise contracts.",
        "The company operates in 12 countries across EMEA and APAC.",
    ]
    # Use the exact same strings so Jaccard = 1.0
    retrieved = relevant[:]
    score = compute_retrieval_precision(retrieved, relevant)
    assert score == pytest.approx(1.0)


def test_retrieval_precision_none_relevant_returns_0():
    """When no retrieved chunk is relevant, precision should be 0.0."""
    relevant = [
        "Revenue in Q3 was $10M driven by enterprise contracts.",
    ]
    retrieved = [
        "The weather in London is typically overcast in November.",
        "Pasta is a staple food in Italian cuisine.",
    ]
    score = compute_retrieval_precision(retrieved, relevant)
    assert score == pytest.approx(0.0)


def test_retrieval_precision_partial():
    """Half the retrieved chunks are relevant — expect 0.5."""
    relevant = ["The startup raised Series A funding of $5M."]
    retrieved = [
        "The startup raised Series A funding of $5M.",   # relevant
        "Completely unrelated content about cooking.",   # not relevant
    ]
    score = compute_retrieval_precision(retrieved, relevant)
    assert 0.4 <= score <= 0.6


def test_retrieval_precision_empty_retrieved_returns_1():
    """Vacuous precision: nothing retrieved means nothing wrong retrieved."""
    score = compute_retrieval_precision([], ["some relevant context"])
    assert score == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Retrieval recall
# ---------------------------------------------------------------------------


def test_retrieval_recall_all_retrieved_returns_1():
    """When every relevant chunk was retrieved, recall is 1.0."""
    chunks = [
        "The fund targets Series A and Series B investments.",
        "Portfolio companies are headquartered in the US and Europe.",
    ]
    score = compute_retrieval_recall(retrieved_contexts=chunks, relevant_contexts=chunks)
    assert score == pytest.approx(1.0)


def test_retrieval_recall_partial_retrieval():
    """Only one of two relevant chunks is retrieved — recall should be ~0.5."""
    relevant = [
        "The fund targets Series A and Series B investments.",
        "Portfolio companies are headquartered in the US and Europe.",
    ]
    retrieved = [
        "The fund targets Series A and Series B investments.",  # covered
        # Second relevant chunk NOT retrieved
    ]
    score = compute_retrieval_recall(retrieved_contexts=retrieved, relevant_contexts=relevant)
    assert 0.4 <= score <= 0.6


def test_retrieval_recall_nothing_retrieved_returns_0():
    """No retrieved chunks means recall is 0."""
    relevant = ["Important context about the investment thesis."]
    score = compute_retrieval_recall(retrieved_contexts=[], relevant_contexts=relevant)
    assert score == pytest.approx(0.0)


def test_retrieval_recall_no_relevant_returns_1():
    """Vacuous recall: no expected chunks means nothing missed."""
    score = compute_retrieval_recall(retrieved_contexts=["anything"], relevant_contexts=[])
    assert score == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# LLM judges — LIVE (ANALYSIS → Claude) + scripted failure paths only
# ---------------------------------------------------------------------------

CONTEXT = ["Q3 report: revenue grew 40% YoY to $14M; net burn was $1.1M per month."]


def test_faithfulness_live_grounded_vs_ungrounded():
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    require_live("ANTHROPIC_API_KEY")
    grounded = compute_faithfulness("Revenue grew 40% year over year to $14M.", CONTEXT, live_guard())
    ungrounded = compute_faithfulness("Revenue doubled and the company became profitable.", CONTEXT, live_guard())
    assert grounded >= 0.7 and ungrounded <= 0.3, (grounded, ungrounded)


def test_answer_relevance_live_on_vs_off_topic():
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    require_live("ANTHROPIC_API_KEY")
    on = compute_answer_relevance("What was the YoY revenue growth?", "Revenue grew 40% year over year.", live_guard())
    off = compute_answer_relevance("What was the YoY revenue growth?", "The capital of France is Paris.", live_guard())
    assert on >= 0.7 and off <= 0.3, (on, off)


def test_ragas_scorer_live_returns_all_metrics():
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    require_live("ANTHROPIC_API_KEY")
    item = QuestionScoringInput(question="What is the fund size?", ground_truth="$200M",
                                relevant_contexts=["The fund has $200M in committed capital."],
                                retrieved_contexts=["The fund has $200M in committed capital."],
                                answer="The fund size is $200M.")
    scores = RAGASScorer(llm=live_guard()).score(item)
    assert scores.retrieval_precision == 1.0 and scores.retrieval_recall == 1.0
    assert scores.faithfulness >= 0.7 and scores.answer_relevance >= 0.7


@pytest.mark.parametrize("bad", ['{"score": 1.5}', "I cannot evaluate this."])
def test_failure_path_out_of_range_or_unparseable_fails_closed(bad):
    """Scripted failure path only — previously clamped (1.5 → 1.0) or defaulted to 0.0."""
    guard, router = make_guard(bad, bad)
    with pytest.raises(GuardOutputInvalid):
        compute_faithfulness("answer", ["context"], guard)
    assert len(router.calls) == 2 and router.calls[0]["task"] == TaskType.ANALYSIS


def test_failure_path_provider_error_propagates():
    guard, _ = make_guard(error=ConnectionError("network down"))
    with pytest.raises(ConnectionError):
        compute_answer_relevance("question?", "answer.", guard)


def test_dataset_mean_over_items():
    """Scripted scores only to pin the averaging arithmetic."""
    guard, _ = make_guard('{"score": 0.8}', '{"score": 0.6}', '{"score": 0.9}', '{"score": 0.7}')
    item = QuestionScoringInput(question="Q", ground_truth="A", relevant_contexts=["ctx"],
                                retrieved_contexts=["ctx"], answer="A")
    mean, per_item = RAGASScorer(llm=guard).score_dataset([item, item])
    assert len(per_item) == 2
    assert mean.faithfulness == pytest.approx((0.8 + 0.9) / 2)
    assert mean.answer_relevance == pytest.approx((0.6 + 0.7) / 2)
