"""Full market analysis orchestrator — ties together all core components."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

import json

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard
from shared.llm.guard.review import request_review
from shared.utils.logging import get_logger

from app.core.competitor_extractor import CompetitorExtractor
from app.core.peer_comparator import PeerComparator
from app.core.trend_summarizer import TrendSummarizer
from app.core.web_search import WebSearchClient
from app.models.competitor import Competitor
from app.models.market_analysis import MarketAnalysis

logger = get_logger(__name__)

_MARKET_SIZE_THRESHOLDS = {
    # (saturation_score cut-offs) — heuristic based on competitor count
    "small": 3,
    "medium": 8,
    "large": 15,
}


def _infer_market_size(competitor_count: int) -> str:
    if competitor_count <= _MARKET_SIZE_THRESHOLDS["small"]:
        return "small"
    if competitor_count <= _MARKET_SIZE_THRESHOLDS["medium"]:
        return "medium"
    if competitor_count <= _MARKET_SIZE_THRESHOLDS["large"]:
        return "large"
    return "xlarge"


def _infer_saturation(competitor_count: int) -> float:
    """Simple 0-1 saturation heuristic based on competitor count (caps at 20)."""
    return min(competitor_count / 20.0, 1.0)


def _momentum_to_score(momentum: str) -> float:
    mapping = {"positive": 0.75, "neutral": 0.5, "negative": 0.25}
    return mapping.get(momentum, 0.5)


class MarketAnalyzer:
    """Orchestrates a full market analysis pipeline for a given startup."""

    def __init__(
        self,
        search_client: WebSearchClient | None = None,
        competitor_extractor: CompetitorExtractor | None = None,
        trend_summarizer: TrendSummarizer | None = None,
        peer_comparator: PeerComparator | None = None,
    ) -> None:
        self._search = search_client or WebSearchClient()
        self._extractor = competitor_extractor or CompetitorExtractor()
        self._trends = trend_summarizer or TrendSummarizer()
        self._peers = peer_comparator or PeerComparator()

    async def analyze(
        self,
        startup_id: str,
        startup_name: str,
        sector: str,
        stage: str,
        description: str,
        tenant_id: str,
        auth_token: str,  # reserved for downstream service calls
        db: AsyncSession,
        llm: BoundGuard,
    ) -> MarketAnalysis:
        """Run a full market analysis and persist the results.

        Steps:
        1. Web search for market context and competitors.
        2. Extract competitors from search results + startup description.
        3. Summarise sector trends.
        4. Extract TAM indicators from combined content.
        5. Build and persist a MarketAnalysis record.
        6. Persist individual Competitor records.

        Returns the persisted ``MarketAnalysis`` instance.
        """
        startup_uuid = uuid.UUID(startup_id)
        logger.info(
            "Starting market analysis",
            startup_id=startup_id,
            startup_name=startup_name,
            sector=sector,
        )

        # ------------------------------------------------------------------
        # Step 1: Web search for market context
        # ------------------------------------------------------------------
        market_query = f"{sector} market trends funding"
        market_results, market_status = await self._search.search_with_status(market_query, max_results=5,
                                                                               usage=llm.ctx)
        competitor_results, competitor_status = await self._search.search_with_status(
            f"{startup_name} competitors {sector}", max_results=5, usage=llm.ctx
        )
        # "unavailable" is recorded on the analysis — never presented as "nothing on the web"
        web_status = "ok" if market_status == competitor_status == "ok" else (
            market_status if market_status != "ok" else competitor_status)

        all_results = market_results + competitor_results

        # ------------------------------------------------------------------
        # Step 2: Extract competitors
        # ------------------------------------------------------------------
        # From the startup's own description
        text_competitors = self._extractor.extract_from_text(
            text=description,
            startup_name=startup_name,
            llm=llm,
        )

        # From web search content (pass already-fetched results through text extraction)
        web_competitors: list[dict] = []
        for index, result in enumerate(competitor_results):
            content = result.get("content", "")
            source_url = result.get("url", "")
            if content.strip():
                found = self._extractor.extract_from_text(
                    text=content,
                    startup_name=startup_name,
                    llm=llm,
                    source="web",
                    ref=f"web-{index}",
                )
                for comp in found:
                    comp["source_url"] = source_url
                    web_competitors.append(comp)

        # Merge and deduplicate by name
        seen_names: set[str] = set()
        merged_competitors: list[dict] = []
        for comp in text_competitors + web_competitors:
            name_key = comp.get("name", "").strip().lower()
            if name_key and name_key not in seen_names:
                seen_names.add(name_key)
                merged_competitors.append(comp)

        # ------------------------------------------------------------------
        # Step 3: Summarise sector trends
        # ------------------------------------------------------------------
        news_snippets = [r.get("content", "")[:300] for r in market_results if r.get("content")]
        trend_data = self._trends.summarize_sector_trends(
            sector=sector,
            recent_news=news_snippets,
            llm=llm,
        )

        # ------------------------------------------------------------------
        # Step 4: Extract TAM indicators from combined text
        # ------------------------------------------------------------------
        combined_text = description + "\n\n" + "\n\n".join(
            r.get("content", "") for r in all_results
        )
        tam_data = self._trends.extract_tam_indicators(text=combined_text[:4000], llm=llm)

        # ------------------------------------------------------------------
        # Step 5: Build full summary via Claude ANALYSIS
        # ------------------------------------------------------------------
        # Inputs to the summary are partly model output derived from web/document content,
        # so they are passed as untrusted records, never formatted into the instructions.
        summary_record = {
            "startup_name": startup_name, "sector": sector, "stage": stage,
            "competitors": [c.get("name", "") for c in merged_competitors[:10]],
            "momentum": trend_data.get("momentum"), "key_trends": trend_data.get("key_trends", []),
            "tam_notes": tam_data.get("notes", ""), "web_search": web_status,
        }
        summary_result = llm.for_purpose("market.summary").complete(
            TaskType.ANALYSIS,
            "Write a 3-5 sentence executive market-intelligence summary (market opportunity, competitive "
            "intensity, key risks) from the analysis record below. If web_search is not 'ok', say that web "
            "sources were unavailable.",
            untrusted=[llm.untrusted(json.dumps(summary_record, sort_keys=True), source="record", ref="analysis")],
            max_tokens=512,
        )
        summary_text = summary_result.text

        # ------------------------------------------------------------------
        # Step 6: Persist MarketAnalysis record
        # ------------------------------------------------------------------
        sources = [
            {
                "url": r.get("url", ""),
                "title": r.get("title", ""),
                "snippet": r.get("content", "")[:200],
            }
            for r in all_results
            if r.get("url")
        ]

        competitor_count = len(merged_competitors)
        market_size = _infer_market_size(competitor_count)
        saturation = _infer_saturation(competitor_count)
        momentum_score = _momentum_to_score(trend_data.get("momentum", "neutral"))

        tam_notes = tam_data.get("notes") or tam_data.get("tam") or None

        analysis = MarketAnalysis(
            tenant_id=tenant_id,
            startup_id=startup_uuid,
            sector=sector,
            competitor_count=competitor_count,
            market_size_indicator=market_size,
            saturation_score=round(saturation, 4),
            momentum_score=round(momentum_score, 4),
            tam_notes=tam_notes,
            summary=summary_text,
            sources_json=sources,
            analyzed_at=datetime.now(tz=timezone.utc),
            review_required=llm.review_required,
            guard_flags_json=llm.codes() + ([f"web:{web_status}"] if web_status != "ok" else []),
            web_search_status=web_status,
        )
        db.add(analysis)
        await db.flush()  # get analysis.id before adding competitors

        # ------------------------------------------------------------------
        # Step 7: Persist Competitor records
        # ------------------------------------------------------------------
        for comp in merged_competitors:
            competitor = Competitor(
                tenant_id=tenant_id,
                startup_id=startup_uuid,
                competitor_name=comp.get("name", "Unknown"),
                competitor_domain=comp.get("domain") or None,
                relationship=comp.get("relationship", "indirect"),
                funding_stage=comp.get("funding_stage") or None,
                funding_amount_usd=comp.get("funding_amount_usd") or None,
                description=comp.get("description") or None,
                sources_json=(
                    [{"url": comp["source_url"]}] if comp.get("source_url") else None
                ),
                entity_id=None,
            )
            db.add(competitor)

        await db.flush()

        try:
            await request_review(llm, entity_type="market_analysis", entity_id=analysis.id)
        except Exception as exc:  # noqa: BLE001 — flag persisted; publish can be retried
            logger.error("guard_review_publish_failed", error_type=type(exc).__name__)

        logger.info(
            "Market analysis complete",
            startup_id=startup_id,
            competitor_count=competitor_count,
            market_size=market_size,
            momentum=trend_data.get("momentum"),
        )

        return analysis
