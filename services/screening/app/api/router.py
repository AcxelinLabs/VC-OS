"""API router for the Screening service."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.middleware import CurrentUser, get_current_user, require_roles
from shared.db.session import get_tenant_db
from shared.llm.guard import BoundGuard
from shared.llm.guard.deps import caller_bearer_token, get_guard, guard_http_error, is_model_failure
from shared.utils.logging import get_logger

from app.core.ranking_service import RankingService
from app.core.screening_service import ScreeningService
from app.models.score_result import ScoreResult
from app.models.scorecard_template import ScorecardTemplate
from app.models.startup import Startup
from app.schemas.screening import (
    RankedStartup,
    ScoreRequest,
    ScoreResultRead,
    ScorecardTemplateCreate,
    ScorecardTemplateListResponse,
    ScorecardTemplateRead,
    StartupCreate,
    StartupListResponse,
    StartupRead,
)

logger = get_logger(__name__)

router = APIRouter(prefix="/v1", tags=["screening"])

_screening_service = ScreeningService()
_ranking_service = RankingService()


# ---------------------------------------------------------------------------
# Startup endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/startups",
    response_model=StartupRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_startup(
    body: StartupCreate,
    user: Annotated[CurrentUser, Depends(require_roles("analyst", "partner", "admin"))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> StartupRead:
    """Create a new startup record (analyst+ role required)."""
    startup = Startup(
        id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        name=body.name,
        domain=body.domain,
        sector=body.sector,
        stage=body.stage,
        geo=body.geo,
        description=body.description,
        metadata_json=body.metadata_json,
        entity_id=body.entity_id,
        status="new",
    )
    db.add(startup)
    await db.flush()
    await db.refresh(startup)
    return StartupRead.model_validate(startup)


@router.get("/startups", response_model=StartupListResponse)
async def list_startups(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: str | None = Query(None, alias="status"),
    sector: str | None = Query(None),
    stage: str | None = Query(None),
) -> StartupListResponse:
    """List startups for the current tenant, with optional filters and pagination."""
    base_query = select(Startup).where(Startup.tenant_id == user.tenant_id)
    count_query = select(func.count()).select_from(Startup).where(
        Startup.tenant_id == user.tenant_id
    )

    if status_filter:
        base_query = base_query.where(Startup.status == status_filter)
        count_query = count_query.where(Startup.status == status_filter)
    if sector:
        base_query = base_query.where(Startup.sector == sector)
        count_query = count_query.where(Startup.sector == sector)
    if stage:
        base_query = base_query.where(Startup.stage == stage)
        count_query = count_query.where(Startup.stage == stage)

    # Get total count
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Paginate
    offset = (page - 1) * page_size
    stmt = base_query.offset(offset).limit(page_size)
    result = await db.execute(stmt)
    startups = result.scalars().all()

    return StartupListResponse(
        items=[StartupRead.model_validate(s) for s in startups],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/startups/{startup_id}", response_model=StartupRead)
async def get_startup(
    startup_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> StartupRead:
    """Get a single startup by ID."""
    stmt = select(Startup).where(
        Startup.id == startup_id,
        Startup.tenant_id == user.tenant_id,
    )
    result = await db.execute(stmt)
    startup = result.scalar_one_or_none()
    if startup is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Startup {startup_id} not found",
        )
    return StartupRead.model_validate(startup)


@router.post("/startups/{startup_id}/score", response_model=ScoreResultRead)
async def trigger_scoring(
    startup_id: uuid.UUID,
    request: Request,
    user: Annotated[CurrentUser, Depends(require_roles("analyst", "partner", "admin"))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    guard: Annotated[BoundGuard, Depends(get_guard)],
    body: ScoreRequest | None = None,
) -> ScoreResultRead:
    """Trigger scoring for a startup (analyst+ role required).

    Downstream calls (RAG) use the CALLER's bearer token from the Authorization header
    (F02-NR-10) — previously a token was read from the request body. Model calls go through
    the AI guard; if the model fails or returns invalid output twice, nothing is stored.
    """
    try:
        score_result = await _screening_service.score_startup(
            startup_id=str(startup_id),
            tenant_id=user.tenant_id,
            auth_token=caller_bearer_token(request),
            db=db,
            llm=guard,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        await db.rollback()
        if is_model_failure(exc):  # GuardBlocked / GuardOutputInvalid / provider errors
            raise guard_http_error(exc) from exc
        raise

    return ScoreResultRead.model_validate(score_result)


@router.get("/startups/{startup_id}/scorecard", response_model=ScoreResultRead)
async def get_latest_scorecard(
    startup_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> ScoreResultRead:
    """Get the latest ScoreResult for a startup."""
    from sqlalchemy import desc

    stmt = (
        select(ScoreResult)
        .where(
            ScoreResult.startup_id == startup_id,
            ScoreResult.tenant_id == user.tenant_id,
        )
        .order_by(desc(ScoreResult.scored_at))
        .limit(1)
    )
    result = await db.execute(stmt)
    score_result = result.scalar_one_or_none()
    if score_result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No scorecard found for startup {startup_id}",
        )
    return ScoreResultRead.model_validate(score_result)


# ---------------------------------------------------------------------------
# Pipeline / Ranking endpoint
# ---------------------------------------------------------------------------


@router.get("/pipeline/ranked", response_model=list[RankedStartup])
async def ranked_pipeline(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sector: str | None = Query(None),
    stage: str | None = Query(None),
) -> list[RankedStartup]:
    """Get startups ranked by composite_score descending."""
    return await _ranking_service.get_ranked_pipeline(
        db=db,
        tenant_id=user.tenant_id,
        page=page,
        page_size=page_size,
        sector=sector,
        stage=stage,
    )


# ---------------------------------------------------------------------------
# Scorecard template endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/scorecards",
    response_model=ScorecardTemplateRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_scorecard_template(
    body: ScorecardTemplateCreate,
    user: Annotated[CurrentUser, Depends(require_roles("admin", "partner"))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> ScorecardTemplateRead:
    """Create a new scorecard template (admin/partner role required)."""
    template = ScorecardTemplate(
        id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        name=body.name,
        is_default=body.is_default,
        dimensions_json=[d.model_dump() for d in body.dimensions_json],
        thesis_filters_json=body.thesis_filters_json.model_dump(),
    )
    db.add(template)
    await db.flush()
    await db.refresh(template)
    return ScorecardTemplateRead.model_validate(template)


@router.get("/scorecards", response_model=ScorecardTemplateListResponse)
async def list_scorecard_templates(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> ScorecardTemplateListResponse:
    """List scorecard templates for the current tenant."""
    stmt = select(ScorecardTemplate).where(
        ScorecardTemplate.tenant_id == user.tenant_id
    )
    result = await db.execute(stmt)
    templates = result.scalars().all()

    return ScorecardTemplateListResponse(
        items=[ScorecardTemplateRead.model_validate(t) for t in templates],
        total=len(templates),
    )
