"""Web search with an explicit outcome (specs F28-T01, F28-NR-02/NR-03).

The previous client returned ``[]`` for "no API key", "provider error" and "no results"
alike, so callers could present "search did not run" as "nothing on the web". Here every
search returns a :class:`SearchOutcome` whose ``status`` says which one happened, and
:meth:`WebSearch.require` raises :class:`WebSearchUnavailable` for callers that must not
continue without search (e.g. adverse-event screening).

Provider: Tavily (``TAVILY_API_KEY``; ``WEB_SEARCH_PROVIDER=tavily``). Query text and API
keys are never logged; outcomes are counted in Prometheus (``vcos_web_search_total``).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import httpx

from shared.observability.metrics import WEB_SEARCH_TOTAL
from shared.utils.logging import get_logger

logger = get_logger(__name__)

TAVILY_URL = "https://api.tavily.com/search"

OK = "ok"
NO_RESULTS = "no_results"
UNAVAILABLE_NO_KEY = "unavailable:no_key"
UNAVAILABLE_ERROR = "unavailable:error"
UNAVAILABLE_PROVIDER = "unavailable:unknown_provider"
# the tenant turned web research off in its workspace settings (F29-NR-15): nothing is sent
UNAVAILABLE_DISABLED = "unavailable:disabled"


class WebSearchUnavailable(RuntimeError):
    """Search did not run (no key / provider error). Never report this as 'no results'."""

    def __init__(self, status: str) -> None:
        super().__init__(status)
        self.status = status


@dataclass
class SearchResult:
    url: str
    title: str
    content: str
    relevance: float


@dataclass
class SearchOutcome:
    status: str                                   # ok | no_results | unavailable:<reason>
    results: list[SearchResult] = field(default_factory=list)
    error_type: str | None = None

    @property
    def available(self) -> bool:
        return self.status in (OK, NO_RESULTS)

    def as_dicts(self) -> list[dict]:
        return [{"url": r.url, "title": r.title, "content": r.content, "relevance": r.relevance}
                for r in self.results]


class WebSearch:
    """Provider-neutral web search. Construct once per process; safe for concurrent use."""

    def __init__(self, provider: str | None = None, api_key: str | None = None, *, base_url: str = TAVILY_URL,
                 timeout: float = 15.0, http: httpx.AsyncClient | None = None, purpose: str = "unspecified") -> None:
        self.provider = (provider or os.getenv("WEB_SEARCH_PROVIDER", "tavily")).lower()
        self._api_key = os.getenv("TAVILY_API_KEY", "") if api_key is None else api_key
        self._base_url = base_url
        self._timeout = timeout
        self._http = http
        self.purpose = purpose

    @property
    def configured(self) -> bool:
        return self.provider == "tavily" and bool(self._api_key)

    def _record(self, outcome: SearchOutcome) -> SearchOutcome:
        WEB_SEARCH_TOTAL.labels(provider=self.provider, purpose=self.purpose, status=outcome.status).inc()
        if not outcome.available:
            logger.warning("web_search_unavailable", provider=self.provider, purpose=self.purpose,
                           status=outcome.status, error_type=outcome.error_type)
        return outcome

    async def search(self, query: str, max_results: int = 5, *, usage) -> SearchOutcome:
        """Run one search. ``usage`` is the caller's request context (a ``GuardContext``: tenant_id,
        user_sub, workflow_id) — every provider request is a paid call attributed to that tenant
        (F19-NR-20, catalog tool ``tavily:search``). It is required so no paid call goes unattributed."""
        if not getattr(usage, "tenant_id", None):
            raise ValueError("web search needs the caller's tenant context (usage=...) for cost attribution")
        if getattr(usage, "web_research_enabled", True) is False:
            return self._record(SearchOutcome(UNAVAILABLE_DISABLED))     # no request, no cost (F29-NR-15)
        if self.provider != "tavily":
            return self._record(SearchOutcome(UNAVAILABLE_PROVIDER))
        if not self._api_key:
            return self._record(SearchOutcome(UNAVAILABLE_NO_KEY))
        client = self._http or httpx.AsyncClient(timeout=self._timeout)
        try:
            resp = await client.post(self._base_url, json={"api_key": self._api_key, "query": query,
                                                           "max_results": max_results})
            resp.raise_for_status()
            self._record_usage(usage)          # the provider answered: one billed request
            data = resp.json()
            raw = data.get("results")
            if not isinstance(raw, list):
                raise ValueError("provider response has no results list")
        except Exception as exc:  # noqa: BLE001 — reported as an explicit status
            return self._record(SearchOutcome(UNAVAILABLE_ERROR, error_type=type(exc).__name__))
        finally:
            if self._http is None:
                await client.aclose()
        results = [SearchResult(url=str(r.get("url", "")), title=str(r.get("title", "")),
                                content=str(r.get("content", "")), relevance=float(r.get("score") or 0.0))
                   for r in raw if isinstance(r, dict)]
        return self._record(SearchOutcome(OK if results else NO_RESULTS, results))

    def _record_usage(self, usage) -> None:
        from shared.llm.usage import record_tool

        record_tool(tenant_id=usage.tenant_id, purpose=self.purpose, tool_key=f"{self.provider}:search",
                    user_sub=getattr(usage, "user_sub", None), workflow_id=getattr(usage, "workflow_id", None))

    async def require(self, query: str, max_results: int = 5, *, usage) -> SearchOutcome:
        """Like :meth:`search` but raises :class:`WebSearchUnavailable` if search did not run."""
        outcome = await self.search(query, max_results, usage=usage)
        if not outcome.available:
            raise WebSearchUnavailable(outcome.status)
        return outcome
