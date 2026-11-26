"""Market-intel adapter over the shared web search (specs F28-T01/T11).

Replaces the old Tavily client that returned ``[]`` for "no key", "provider error" and
"no results" alike. Two entry points:

- :meth:`WebSearchClient.search_with_status` — (results, status) for pipelines that can
  continue without the web but must RECORD that it was unavailable (market analysis);
- :meth:`WebSearchClient.search` — results, or :class:`WebSearchUnavailable` if search did
  not run (callers that cannot produce a meaningful answer without it).
"""
from __future__ import annotations

from shared.web_research import WebSearch, WebSearchUnavailable

__all__ = ["WebSearchClient", "WebSearchUnavailable"]


class WebSearchClient:
    """Thin adapter; provider and key come from env (WEB_SEARCH_PROVIDER, TAVILY_API_KEY)."""

    def __init__(self, purpose: str = "market", web_search: WebSearch | None = None) -> None:
        self._web = web_search or WebSearch(purpose=purpose)

    async def search_with_status(self, query: str, max_results: int = 5, *, usage) -> tuple[list[dict], str]:
        """``usage``: the request's GuardContext — the paid search is attributed to its tenant."""
        outcome = await self._web.search(query, max_results, usage=usage)
        return outcome.as_dicts(), outcome.status

    async def search(self, query: str, max_results: int = 5, *, usage) -> list[dict]:
        outcome = await self._web.require(query, max_results, usage=usage)
        return outcome.as_dicts()
