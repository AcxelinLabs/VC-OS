from typing import Literal

from pydantic import BaseModel

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger
from shared.web_research import WebSearch, WebSearchUnavailable

logger = get_logger(__name__)

EVENT_TYPES = [
    "litigation",
    "fraud",
    "sanctions",
    "regulatory_action",
    "negative_press",
]


class AdverseEvent(BaseModel):
    """The only shape accepted from the model (F02-NR-04)."""

    entity_name: str
    event_type: Literal["litigation", "fraud", "sanctions", "regulatory_action", "negative_press"]
    description: str
    source_url: str | None = None
    severity: Literal["low", "medium", "high", "critical"]


# Re-exported: the risk API maps it to 503 "web search unavailable".
__all__ = ["AdverseEvent", "AdverseEventDetector", "WebSearchUnavailable"]

_SYSTEM_PROMPT = """You are a due diligence analyst for a venture capital firm.
Analyze the search results about the given entity and identify any adverse events.

Classify each event into one of these types:
litigation, fraud, sanctions, regulatory_action, negative_press

For each adverse event found, provide:
- entity_name: the name of the person or company
- event_type: one of the types above
- description: brief description of the event
- source_url: URL of the source (if available)
- severity: low, medium, high, or critical

Respond ONLY with a JSON array of adverse event objects.
If no adverse events found, respond with an empty array [].
"""


class AdverseEventDetector:
    """Screens entities for adverse news and events."""

    async def screen(
        self,
        names: list[str],
        search_client: WebSearch,
        llm: BoundGuard,
    ) -> list[dict]:
        """Screen names for adverse events using web search and guarded LLM analysis.

        Fails closed (F02-R-04): a failed screen for any name raises instead of being
        skipped — a skipped name used to look exactly like a clean result. Logs carry no
        names or queries (people's names are personal data, R-PII-01).

        Returns:
            List of adverse event dicts with keys:
            entity_name, event_type, description, source_url, severity.
        """
        if not names:
            return []

        all_events: list[dict] = []
        for index, name in enumerate(names):
            try:
                all_events.extend(await self._screen_entity(name, search_client, llm))
            except Exception as exc:
                logger.error("adverse_event_screen_failed", name_index=index, error_type=type(exc).__name__)
                raise
        return all_events

    async def _screen_entity(
        self,
        name: str,
        search_client: WebSearch,
        llm: BoundGuard,
    ) -> list[dict]:
        """Screen a single entity for adverse events."""
        search_queries = [
            f"{name} lawsuit litigation",
            f"{name} fraud investigation",
            f"{name} sanctions regulatory action",
        ]

        # Every query must actually run: if any search is unavailable the screen is incomplete
        # and is NOT reported (a missed "fraud" query would look clean). "No results" is fine.
        search_results: list[str] = []
        for query in search_queries:
            outcome = await search_client.require(query, usage=llm.ctx)   # raises WebSearchUnavailable; billed to the tenant
            for r in outcome.results:
                search_results.append(f"{r.title}\n{r.url}\n{r.content}")

        if not search_results:
            return []

        # Web pages are the classic indirect-injection channel: every result is a separate
        # untrusted item (source="web"); the screened name is user input (source="user").
        result = llm.for_purpose("risk.adverse_events").complete(
            TaskType.ANALYSIS,
            "Identify adverse events about the entity named in the 'user' item, using only the web "
            "search results below.",
            untrusted=[llm.untrusted(f"Entity name: {name}", source="user", ref="entity"),
                       *[llm.untrusted(r, source="web", ref=f"result-{i}") for i, r in enumerate(search_results)]],
            system=_SYSTEM_PROMPT,
            max_tokens=4096,
            output=list[AdverseEvent],
        )
        return [event.model_dump() for event in result.data]
