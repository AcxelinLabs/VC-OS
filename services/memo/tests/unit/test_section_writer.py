"""SectionWriter through the real AI guard (F02-T04/T07)."""

import json

import pytest

from app.core.section_writer import SectionWriter
from shared.llm.client import TaskType
from shared.llm.guard import GuardOutputInvalid
from shared.testing_guard import make_guard

CONTEXT = {
    "startup_name": "TestCo",
    "rag_chunks": [{"text": "TestCo has 100k users.", "chunk_id": "c1"},
                   {"text": "TestCo raised $2M seed.", "chunk_id": "c2"}],
    "score_data": {"composite_score": 72.5},
    "financial_data": {"kpis": {"arr": 1_000_000}},
    "market_data": {"summary": "large market"},
}


@pytest.fixture
def writer():
    return SectionWriter()


def test_section_uses_memo_draft_and_sends_context_as_untrusted_items(writer):
    guard, router = make_guard("TestCo is a SaaS company.")
    text, rec = writer.write_section("traction", CONTEXT, guard)
    assert (text, rec) == ("TestCo is a SaaS company.", None)
    call = router.calls[0]
    assert call["task"] == TaskType.MEMO_DRAFT
    assert '<untrusted_document id="c1" source="document">' in call["prompt"]
    assert '<untrusted_document id="financial_data" source="record">' in call["prompt"]
    assert 'id="market_data"' not in call["prompt"]          # traction uses financial data only
    assert "TestCo" not in call["system"]


def test_recommendation_is_structured_and_uses_ic_memo(writer):
    guard, router = make_guard(json.dumps({"recommendation": "pass", "text": "We would not advance."}))
    text, rec = writer.write_section("recommendation", CONTEXT, guard)
    assert rec == "pass" and text == "We would not advance."  # old keyword parsing would say "advance"
    assert router.calls[0]["task"] == TaskType.IC_MEMO


def test_invalid_recommendation_fails_closed(writer):
    guard, _ = make_guard('{"recommendation": "maybe", "text": "x"}', "still not json")
    with pytest.raises(GuardOutputInvalid):
        writer.write_section("recommendation", CONTEXT, guard)


def test_llm_error_propagates_instead_of_writing_an_error_into_the_memo(writer):
    guard, _ = make_guard(error=RuntimeError("LLM down"))
    with pytest.raises(RuntimeError):
        writer.write_section("market", CONTEXT, guard)


def test_unknown_section_is_an_error(writer):
    guard, _ = make_guard("x")
    with pytest.raises(KeyError):
        writer.write_section("not_a_section", CONTEXT, guard)


# ---- LIVE (real Claude, R-EV-08) ---------------------------------------------------------

def test_live_section_uses_only_the_evidence():
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    from shared.testing_live import live_guard, require_live

    require_live("ANTHROPIC_API_KEY")
    context = {"startup_name": "Acme Robotics",
               "rag_chunks": [{"chunk_id": "c1", "text": "Acme Robotics reported $4.2M ARR at the end of 2024, "
                                                          "up from $1.4M in 2023, with 42 enterprise customers."}]}
    text, recommendation = SectionWriter().write_section("traction", context, live_guard(purpose="memo"))
    assert recommendation is None and "4.2" in text


def test_live_recommendation_section_returns_a_valid_decision():
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    from shared.testing_live import live_guard, require_live

    require_live("ANTHROPIC_API_KEY")
    context = {"startup_name": "Acme Robotics",
               "rag_chunks": [{"chunk_id": "c1", "text": "ARR $4.2M, 128% NRR, experienced founders, no patents."}],
               "score_data": {"composite_score": 66.0}}
    text, recommendation = SectionWriter().write_section("recommendation", context, live_guard(purpose="memo"))
    assert recommendation in {"advance", "watch", "pass"} and text.strip()
