"""F29-NR-15 in market intelligence: with the tenant's web research off, the market adapter reports
``unavailable:disabled`` (recorded on the analysis as the web status) and sends no request."""

import dataclasses

import httpx
import pytest

from app.core.web_search import WebSearchClient, WebSearchUnavailable
from shared.llm.guard import GuardContext
from shared.web_research import WebSearch

CTX = GuardContext(tenant_id="fund-a", purpose="market", user_sub="u1")


def _client(sent: list) -> WebSearchClient:
    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"results": [{"url": "https://a.example", "title": "t", "content": "c"}]})
    return WebSearchClient(web_search=WebSearch(api_key="test-key",
                                                http=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
                                                purpose="market"))


@pytest.mark.asyncio
async def test_switched_off_tenant_gets_a_disabled_status_and_no_request():
    sent: list = []
    results, status = await _client(sent).search_with_status("fintech market", usage=dataclasses.replace(
        CTX, web_research_enabled=False))
    assert (results, status, sent) == ([], "unavailable:disabled", [])
    with pytest.raises(WebSearchUnavailable) as exc:
        await _client(sent).search("acme competitors", usage=dataclasses.replace(CTX, web_research_enabled=False))
    assert exc.value.status == "unavailable:disabled" and sent == []


@pytest.mark.asyncio
async def test_switched_on_tenant_searches():
    sent: list = []
    results, status = await _client(sent).search_with_status("fintech market", usage=CTX)
    assert status == "ok" and len(results) == 1 and len(sent) == 1
