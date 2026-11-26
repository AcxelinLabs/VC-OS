from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.middleware import CurrentUser, deny_startup_sandbox, get_current_user
from shared.db.session import get_tenant_db
from shared.llm.guard import BoundGuard
from shared.llm.guard.deps import get_guard, guard_http_error, is_model_failure

from app.core.portfolio_service import PortfolioService
from app.core.report_generator import ReportGenerator
from app.schemas.portfolio import (
    PortfolioAlertAcknowledge,
    PortfolioAlertRead,
    PortfolioHealthScoreRead,
    PortfolioReportRead,
    PortfolioReportRequest,
    WatchlistConfigCreate,
    WatchlistConfigRead,
)

# VC-firm-only service: startup-sandbox tenants get 403 on every route (F01-T12, NR-11).
router = APIRouter(dependencies=[Depends(deny_startup_sandbox)])
portfolio_service = PortfolioService()
report_generator = ReportGenerator()


@router.get("/v1/portfolio/health", response_model=list[PortfolioHealthScoreRead])
async def get_portfolio_health(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    """Return the latest health score for every startup in the portfolio."""
    scores = await portfolio_service.get_portfolio_health(db, user.tenant_id)
    return scores


@router.get(
    "/v1/portfolio/{startup_id}/health",
    response_model=PortfolioHealthScoreRead | None,
)
async def get_startup_health(
    startup_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    """Return the latest health score for a single startup."""
    return await portfolio_service.get_startup_health(startup_id, db, user.tenant_id)


@router.get("/v1/portfolio/alerts", response_model=list[PortfolioAlertRead])
async def get_alerts(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    startup_id: str | None = None,
):
    """Return active (unacknowledged) alerts, optionally filtered by startup."""
    return await portfolio_service.get_active_alerts(db, user.tenant_id, startup_id)


@router.post("/v1/portfolio/{startup_id}/alerts/acknowledge")
async def acknowledge_alert(
    startup_id: str,
    body: PortfolioAlertAcknowledge,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    """Acknowledge a specific alert."""
    alert = await portfolio_service.acknowledge_alert(
        alert_id=body.alert_id,
        acknowledged_by=user.email,
        db=db,
        tenant_id=user.tenant_id,
    )
    await db.commit()
    return {"acknowledged": alert is not None, "alert_id": body.alert_id}


@router.post(
    "/v1/portfolio/{startup_id}/watchlist",
    response_model=WatchlistConfigRead,
)
async def upsert_watchlist(
    startup_id: str,
    body: WatchlistConfigCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    """Create or update watchlist configuration for a startup."""
    config = await portfolio_service.watchlist_service.update_config(
        startup_id=startup_id,
        config_data=body.model_dump(),
        db=db,
        tenant_id=user.tenant_id,
    )
    await db.commit()
    return config


@router.get(
    "/v1/portfolio/{startup_id}/watchlist",
    response_model=WatchlistConfigRead | None,
)
async def get_watchlist(
    startup_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    """Get watchlist configuration for a startup."""
    return await portfolio_service.watchlist_service.get_config(
        startup_id=startup_id,
        db=db,
        tenant_id=user.tenant_id,
    )


@router.post("/v1/portfolio/report", response_model=PortfolioReportRead)
async def generate_report(
    body: PortfolioReportRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    guard: Annotated[BoundGuard, Depends(get_guard)],
):
    """Generate a narrative portfolio report through the AI guard (F02)."""
    scores = await portfolio_service.get_portfolio_health(db, user.tenant_id)

    companies: list[dict] = []
    for s in scores:
        if body.startup_ids and str(s.startup_id) not in body.startup_ids:
            continue
        alerts = await portfolio_service.get_active_alerts(
            db, user.tenant_id, str(s.startup_id)
        )
        companies.append({
            "name": str(s.startup_id),
            "health_score": s.overall_score,
            "alerts": [
                {"severity": a.severity, "title": a.title} for a in alerts
            ],
            "kpis": s.kpis_snapshot_json or {},
        })

    try:
        report_text, review_required = report_generator.generate_portfolio_report(companies, guard)
    except Exception as exc:
        if is_model_failure(exc):
            raise guard_http_error(exc) from exc
        raise

    return PortfolioReportRead(
        report_text=report_text,
        generated_at=datetime.now(timezone.utc),
        company_count=len(companies),
        review_required=review_required,
    )
