"""TrendSummarizer (F02-T04). Live tests use the real router: SUMMARIZE_SHORT and EXTRACTION
→ local Ollama llama3.2."""
from __future__ import annotations

import pytest

from app.core.trend_summarizer import TrendSummarizer
from shared.llm.guard import GuardOutputInvalid
from shared.testing_guard import make_guard
from shared.testing_live import live_guard, require_ollama


@pytest.fixture
def summarizer() -> TrendSummarizer:
    return TrendSummarizer()


def test_summarize_sector_live(summarizer):
    require_ollama("llama3.2")
    result = summarizer.summarize_sector_trends(
        sector="fintech",
        recent_news=["Fintech funding hit a record in Q2 as embedded payments startups raised large rounds.",
                     "Open banking adoption keeps growing across Europe."],
        llm=live_guard(purpose="test"),
    )
    assert result["summary"].strip()
    assert result["momentum"] in {"positive", "neutral", "negative"}
    assert isinstance(result["key_trends"], list)


def test_extract_tam_indicators_live(summarizer):
    require_ollama("llama3.2")
    result = summarizer.extract_tam_indicators(
        text="The global SMB accounting software market (TAM) is estimated at $50 billion; the serviceable "
             "market (SAM) in North America is $10 billion, and the company targets a SOM of $2 billion.",
        llm=live_guard(purpose="test"),
    )
    assert result["tam"] and "50" in result["tam"], result


def test_empty_text_needs_no_call(summarizer):
    guard, router = make_guard()
    assert summarizer.extract_tam_indicators("   ", guard) == {"tam": None, "sam": None, "som": None, "notes": ""}
    assert router.calls == []


def test_failure_path_invalid_momentum_twice_raises(summarizer):
    """Scripted failure path only (the old code silently returned 'neutral')."""
    bad = '{"summary": "x", "momentum": "sideways", "key_trends": []}'
    guard, _ = make_guard(bad, bad)
    with pytest.raises(GuardOutputInvalid):
        summarizer.summarize_sector_trends("fintech", ["news"], guard)
