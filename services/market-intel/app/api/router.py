"""FastAPI router for the Market & Competitive Intelligence service.

All endpoints are tenant-scoped (derived from the JWT ``tenant_id`` claim) and
require a valid bearer token.
"""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.market_analyzer import MarketAnalyzer
from app.core.peer_comparator import PeerComparator
from app.models.competitor import Competitor
from app.models.market_analysis import MarketAnalysis
from app.schemas.market import (
    AnalyzeRequest,
    CompetitorRead,
    MarketAnalysisRead,
    PeerComparisonResponse,
    TrendSummaryResponse,
)
from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import get_tenant_db
from shared.llm.guard import BoundGuard
from shared.llm.guard.deps import get_guard, guard_http_error, is_model_failure
from shared.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# POST /v1/market/analyze/{startup_id}
# ---------------------------------------------------------------------------


@router.post(
    "/v1/market/analyze/{startup_id}",
    response_model=MarketAnalysisRead,
    status_code=status.HTTP_201_CREATED,
)
async def trigger_analysis(
    startup_id: uuid.UUID,
    payload: AnalyzeRequest,
    current_user: Annotated[CurrentUser, Depends(get_current_user)] = None,
    db: AsyncSession = Depends(get_tenant_db),
    guard: BoundGuard = Depends(get_guard),
) -> MarketAnalysisRead:
    """Trigger a full market analysis for the given startup.

    Model calls go through the AI guard (F02). If web search is unavailable the analysis is
    still produced from the description, and ``web_search_status`` says so (F28-NR-03).
    """
    try:
        analysis = await MarketAnalyzer().analyze(
            startup_id=str(startup_id),
            startup_name=payload.startup_name,
            sector=payload.sector,
            stage=payload.stage,
            description=payload.description,
            tenant_id=current_user.tenant_id,
            auth_token="",
            db=db,
            llm=guard,
        )
    except Exception as exc:
        await db.rollback()
        if is_model_failure(exc):
            raise guard_http_error(exc) from exc
        raise

    return MarketAnalysisRead.model_validate(analysis)


# ---------------------------------------------------------------------------
# GET /v1/market/{startup_id}
# ---------------------------------------------------------------------------


@router.get("/v1/market/{startup_id}", response_model=MarketAnalysisRead)
async def get_analysis(
    startup_id: uuid.UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)] = None,
    db: AsyncSession = Depends(get_tenant_db),
) -> MarketAnalysisRead:
    """Return the latest market analysis for a startup."""
    result = await db.execute(
        select(MarketAnalysis)
        .where(
            MarketAnalysis.startup_id == startup_id,
            MarketAnalysis.tenant_id == current_user.tenant_id,
        )
        .order_by(MarketAnalysis.analyzed_at.desc())
        .limit(1)
    )
    analysis = result.scalar_one_or_none()
    if analysis is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No market analysis found for startup {startup_id}",
        )

    return MarketAnalysisRead.model_validate(analysis)


# ---------------------------------------------------------------------------
# GET /v1/market/{startup_id}/competitors
# ---------------------------------------------------------------------------


@router.get(
    "/v1/market/{startup_id}/competitors",
    response_model=list[CompetitorRead],
)
async def list_competitors(
    startup_id: uuid.UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)] = None,
    db: AsyncSession = Depends(get_tenant_db),
) -> list[CompetitorRead]:
    """List all competitors identified for a startup."""
    result = await db.execute(
        select(Competitor)
        .where(
            Competitor.startup_id == startup_id,
            Competitor.tenant_id == current_user.tenant_id,
        )
        .order_by(Competitor.competitor_name)
    )
    rows = result.scalars().all()

    return [CompetitorRead.model_validate(r) for r in rows]


# ---------------------------------------------------------------------------
# GET /v1/market/{startup_id}/trends
# ---------------------------------------------------------------------------


@router.get(
    "/v1/market/{startup_id}/trends",
    response_model=TrendSummaryResponse,
)
async def get_trends(
    startup_id: uuid.UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)] = None,
    db: AsyncSession = Depends(get_tenant_db),
) -> TrendSummaryResponse:
    """Return trend data extracted from the latest market analysis."""
    result = await db.execute(
        select(MarketAnalysis)
        .where(
            MarketAnalysis.startup_id == startup_id,
            MarketAnalysis.tenant_id == current_user.tenant_id,
        )
        .order_by(MarketAnalysis.analyzed_at.desc())
        .limit(1)
    )
    analysis = result.scalar_one_or_none()
    if analysis is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No market analysis found for startup {startup_id}",
        )

    # Derive momentum label from score
    if analysis.momentum_score >= 0.6:
        momentum = "positive"
    elif analysis.momentum_score <= 0.35:
        momentum = "negative"
    else:
        momentum = "neutral"

    # Extract key trends from sources_json if available
    key_trends: list[str] = []
    if analysis.sources_json:
        for source in analysis.sources_json:
            title = source.get("title", "")
            if title:
                key_trends.append(title)

    return TrendSummaryResponse(
        sector=analysis.sector,
        summary=analysis.summary or "",
        momentum=momentum,
        key_trends=key_trends,
        tam_notes=analysis.tam_notes,
        tam_indicators=None,
    )


# ---------------------------------------------------------------------------
# GET /v1/market/{startup_id}/peers
# ---------------------------------------------------------------------------


@router.get(
    "/v1/market/{startup_id}/peers",
    response_model=PeerComparisonResponse,
)
async def get_peers(
    startup_id: uuid.UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)] = None,
    db: AsyncSession = Depends(get_tenant_db),
    guard: BoundGuard = Depends(get_guard),
) -> PeerComparisonResponse:
    """Return peer comparison data for a startup.

    Uses competitor records as proxy peers for comparison.
    """
    # Get the latest analysis for sector/stage context
    analysis_result = await db.execute(
        select(MarketAnalysis)
        .where(
            MarketAnalysis.startup_id == startup_id,
            MarketAnalysis.tenant_id == current_user.tenant_id,
        )
        .order_by(MarketAnalysis.analyzed_at.desc())
        .limit(1)
    )
    analysis = analysis_result.scalar_one_or_none()
    if analysis is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No market analysis found for startup {startup_id}",
        )

    # Get competitors as peer proxies
    comp_result = await db.execute(
        select(Competitor)
        .where(
            Competitor.startup_id == startup_id,
            Competitor.tenant_id == current_user.tenant_id,
        )
        .limit(5)
    )
    competitors = comp_result.scalars().all()

    peers = [
        {
            "name": c.competitor_name,
            "relationship": c.relationship,
            "funding_stage": c.funding_stage,
            "description": c.description,
        }
        for c in competitors
    ]

    # Run peer comparison via LLM
    startup_data = {
        "name": f"Startup {startup_id}",
        "sector": analysis.sector,
        "market_size": analysis.market_size_indicator,
    }
    try:
        comparison = PeerComparator().compare_to_peers(startup=startup_data, peers=peers, llm=guard)
    except Exception as exc:
        if is_model_failure(exc):
            raise guard_http_error(exc) from exc
        raise

    return PeerComparisonResponse(
        startup_id=startup_id,
        sector=analysis.sector,
        stage=analysis.market_size_indicator,
        peers=peers,
        comparison_summary=comparison["comparison_summary"],
        relative_positioning=comparison["relative_positioning"],
        key_differentiators=comparison["key_differentiators"],
    )
