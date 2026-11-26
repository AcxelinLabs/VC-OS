"""Per-tenant attribution of paid web-search calls (F19-NR-20, catalog tool tavily:search).

The success path against the real provider is the paid live test in services/risk (paused until
deployment, R-EV-08); here only the HTTP transport is scripted to produce provider answers and
failures on demand, and the assertions are about attribution, never about search quality.
"""

import httpx
import pytest

from shared.llm import usage as usage_module
from shared.llm.guard import GuardContext
from shared.web_research import WebSearch

CTX = GuardContext(tenant_id="fund-a", purpose="risk", user_sub="u1", workflow_id="wf-9")


def _client(status: int, body: dict | None = None) -> WebSearch:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body or {})
    return WebSearch(api_key="test-key", http=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
                     purpose="risk.adverse_events")


@pytest.fixture
def records():
    out = []
    usage_module.set_usage_sink(out.append)
    yield out
    usage_module.set_usage_sink(None)


@pytest.mark.asyncio
async def test_a_billed_search_is_recorded_for_the_callers_tenant(records):
    outcome = await _client(200, {"results": [{"url": "https://a.example", "title": "t", "content": "c"}]}).search(
        "acme lawsuit", usage=CTX)
    assert outcome.status == "ok"
    (r,) = records
    assert (r.tenant_id, r.kind, r.model, r.purpose, r.calls) == ("fund-a", "tool", "tavily:search",
                                                                   "risk.adverse_events", 1)
    assert r.cost_usd == pytest.approx(0.008) and (r.user_sub, r.workflow_id) == ("u1", "wf-9")
    assert "acme" not in r.model_dump_json()                       # the query is never recorded


@pytest.mark.asyncio
async def test_a_search_with_no_results_is_still_billed(records):
    assert (await _client(200, {"results": []}).search("nothing", usage=CTX)).status == "no_results"
    assert len(records) == 1


@pytest.mark.asyncio
async def test_rejected_or_unsent_requests_are_not_billed(records):
    assert (await _client(401).search("x", usage=CTX)).status == "unavailable:error"
    assert (await WebSearch(api_key="").search("x", usage=CTX)).status == "unavailable:no_key"
    assert records == []


@pytest.mark.asyncio
async def test_a_search_without_tenant_context_is_refused(records):
    with pytest.raises(ValueError, match="tenant context"):
        await _client(200, {"results": []}).search("x", usage=None)
    assert records == []


@pytest.mark.asyncio
async def test_a_tenant_with_web_research_off_sends_nothing_and_pays_nothing(records):
    """F29-NR-15: the switch on the caller's context stops the request before the provider."""
    import dataclasses

    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"results": []})

    client = WebSearch(api_key="test-key", http=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    off = dataclasses.replace(CTX, web_research_enabled=False)
    outcome = await client.search("acme", usage=off)
    assert outcome.status == "unavailable:disabled" and not outcome.available
    assert sent == [] and records == []
