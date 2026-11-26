"""Extract competitor information from text and web search results."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, field_validator

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger

from app.core.web_search import WebSearchClient

logger = get_logger(__name__)


class ExtractedCompetitor(BaseModel):
    """The only shape accepted from the model (F02-NR-04)."""

    name: str
    relationship: Literal["direct", "adjacent", "indirect"]
    description: str = ""

    @field_validator("relationship", mode="before")
    @classmethod
    def _lower(cls, value):
        return value.lower() if isinstance(value, str) else value


def _deduplicate(competitors: list[dict]) -> list[dict]:
    """Deduplicate by lowercased competitor name, keeping the first occurrence."""
    seen: set[str] = set()
    unique: list[dict] = []
    for comp in competitors:
        key = comp.get("name", "").strip().lower()
        if key and key not in seen:
            seen.add(key)
            unique.append(comp)
    return unique


class CompetitorExtractor:
    """Extract competitors from free text and web search results via LLM."""

    # ------------------------------------------------------------------
    # Text-based extraction
    # ------------------------------------------------------------------

    def extract_from_text(
        self,
        text: str,
        startup_name: str,
        llm: BoundGuard,
        source: str = "document",
        ref: str | None = None,
    ) -> list[dict]:
        """Extract competitors mentioned in *text* through the AI guard (F02).

        ``source`` is ``document`` (the startup's own description) or ``web`` (search results).
        Output must be a list of :class:`ExtractedCompetitor`; a failed call or invalid output
        twice raises — the old ``[]`` fallback looked like "no competitors" (F02-R-04).
        Empty text → ``[]`` by rule, without a call.
        """
        if not text.strip():
            return []
        instructions = (
            "Extract every competitor company mentioned in the document about the startup named in the "
            "'record' item. Reply with ONLY a JSON array: "
            '[{"name": "<str>", "relationship": "direct|adjacent|indirect", "description": "<short>"}]'
        )
        result = llm.for_purpose("market.competitors").complete(
            TaskType.EXTRACTION, instructions,
            untrusted=[llm.untrusted(f"Startup name: {startup_name}", source="record", ref="startup"),
                       llm.untrusted(text, source=source, ref=ref)],
            max_tokens=1024, output=list[ExtractedCompetitor],
        )
        normalised = [
            {"name": c.name.strip(), "relationship": c.relationship, "description": c.description}
            for c in result.data if c.name.strip()
        ]
        return _deduplicate(normalised)

    # ------------------------------------------------------------------
    # Web-based extraction
    # ------------------------------------------------------------------

    async def extract_from_web(
        self,
        startup_name: str,
        sector: str,
        search_client: WebSearchClient,
        llm: BoundGuard,
    ) -> list[dict]:
        """Search the web for competitors and extract them from each result (web items).

        Returns a list of dicts with keys:
        ``name``, ``relationship``, ``description``, ``source_url``.
        """
        query = f"{startup_name} competitors {sector}"
        results = await search_client.search(query, max_results=5, usage=llm.ctx)

        all_competitors: list[dict] = []
        for index, result in enumerate(results):
            content = result.get("content", "")
            source_url = result.get("url", "")
            if not content.strip():
                continue

            extracted = self.extract_from_text(
                text=content,
                startup_name=startup_name,
                llm=llm,
                source="web",
                ref=f"web-{index}",
            )
            for comp in extracted:
                comp["source_url"] = source_url
                all_competitors.append(comp)

        # Deduplicate across all results
        return _deduplicate(all_competitors)
