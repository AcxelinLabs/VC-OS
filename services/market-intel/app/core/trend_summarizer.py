"""Summarise market trends and extract TAM indicators through the AI guard (specs F02-T04/T07).

News snippets are web content (classic indirect-injection channel) and document text is
founder content: both go in as untrusted items. Outputs are validated against schemas;
a failed call or invalid output twice raises — the old "neutral momentum" / empty TAM
defaults looked like real findings and are gone (F02-R-04). Raw model output is never
logged (F02-NR-08).
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger

logger = get_logger(__name__)


class TrendSummary(BaseModel):
    summary: str = Field(min_length=1)
    momentum: Literal["positive", "neutral", "negative"]
    key_trends: list[str] = Field(default_factory=list, max_length=20)


class TamIndicators(BaseModel):
    tam: str | None = None
    sam: str | None = None
    som: str | None = None
    notes: str = ""


class TrendSummarizer:
    """Summarise sector trends and extract market-size indicators."""

    def summarize_sector_trends(self, sector: str, recent_news: list[str], llm: BoundGuard) -> dict:
        """Return {summary, momentum, key_trends} for *sector* from recent news (web items)."""
        instructions = (
            "Summarise the current state of the sector named in the 'record' item: funding trends, key "
            "players, market dynamics and growth signals, using the news items as context. Reply with ONLY "
            'JSON: {"summary": "<2-3 sentences>", "momentum": "positive|neutral|negative", '
            '"key_trends": ["<trend>", ...]}'
        )
        untrusted = [llm.untrusted(f"Sector: {sector}", source="record", ref="sector")]
        untrusted += [llm.untrusted(item, source="web", ref=f"news-{i}") for i, item in enumerate(recent_news)]
        result = llm.for_purpose("market.trends").complete(
            TaskType.SUMMARIZE_SHORT, instructions, untrusted=untrusted, max_tokens=512, output=TrendSummary)
        return result.data.model_dump()

    def extract_tam_indicators(self, text: str, llm: BoundGuard) -> dict:
        """Return {tam, sam, som, notes} mentioned in *text*; empty text → empty result by rule."""
        if not text.strip():
            return TamIndicators().model_dump()
        instructions = (
            "Extract market-size figures (TAM, SAM, SOM, with units) mentioned in the document. Reply with "
            'ONLY JSON: {"tam": "<value or null>", "sam": "<value or null>", "som": "<value or null>", '
            '"notes": "<context>"}'
        )
        result = llm.for_purpose("market.tam").complete(
            TaskType.EXTRACTION, instructions, untrusted=[llm.untrusted(text, source="document", ref="text")],
            max_tokens=256, output=TamIndicators)
        return result.data.model_dump()
