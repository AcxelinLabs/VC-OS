"""CompetitorExtractor (F02-T04, F28-T11).

LIVE tests use the real model router (EXTRACTION → local Ollama llama3.2) and real Tavily.
The single scripted test covers a failure path a real model cannot be made to produce on
demand (invalid output twice) — it is not evidence that extraction works.
"""
from __future__ import annotations

import pytest

from app.core.competitor_extractor import CompetitorExtractor, _deduplicate
from app.core.web_search import WebSearchClient
from shared.llm.guard import GuardOutputInvalid
from shared.testing_guard import make_guard
from shared.testing_live import live_guard, require_live, require_ollama

TEXT = ("MyStartup sells expense software to SMBs. Its main direct competitors are Acme Corp and "
        "Beta Inc; Gamma Labs offers an adjacent payroll product.")


@pytest.fixture
def extractor() -> CompetitorExtractor:
    return CompetitorExtractor()


def test_extract_from_text_live(extractor):
    require_ollama("llama3.2")
    guard = live_guard(purpose="test")
    result = extractor.extract_from_text(text=TEXT, startup_name="MyStartup", llm=guard)
    names = {c["name"].lower() for c in result}
    assert {"acme corp", "beta inc"} <= names, result
    assert all(c["relationship"] in {"direct", "adjacent", "indirect"} for c in result)


@pytest.mark.asyncio
async def test_extract_from_web_live(extractor):
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic", "tavily")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    require_live("TAVILY_API_KEY")
    require_ollama("llama3.2")
    result = await extractor.extract_from_web(startup_name="Stripe", sector="payments",
                                              search_client=WebSearchClient(purpose="test"),
                                              llm=live_guard(purpose="test"))
    assert isinstance(result, list)
    assert all(c["source_url"].startswith("http") for c in result)


def test_deduplicate_by_lowercased_name():
    rows = [{"name": "Acme Corp"}, {"name": "acme corp"}, {"name": "Beta Inc"}, {"name": " "}]
    assert [r["name"] for r in _deduplicate(rows)] == ["Acme Corp", "Beta Inc"]


def test_empty_text_needs_no_call(extractor):
    guard, router = make_guard()
    assert extractor.extract_from_text(text="  ", startup_name="X", llm=guard) == [] and router.calls == []


def test_failure_path_invalid_output_twice_raises(extractor):
    """Scripted failure path only (a real model cannot be forced to fail twice)."""
    guard, _ = make_guard("not json {{{", "still not json")
    with pytest.raises(GuardOutputInvalid):
        extractor.extract_from_text(text=TEXT, startup_name="MyStartup", llm=guard)
