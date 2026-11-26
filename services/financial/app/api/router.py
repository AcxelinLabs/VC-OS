import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import get_tenant_db
from shared.llm.guard import BoundGuard
from shared.llm.guard.deps import get_guard, guard_http_error, is_model_failure

from app.core.finance_service import FinanceService
from app.models.financial_anomaly import FinancialAnomaly
from app.models.financial_snapshot import FinancialSnapshot
from app.schemas.financial import (
    AnalyzeRequest,
    AnomalyResponse,
    KPIResponse,
    RunwayScenarioResponse,
    SnapshotListResponse,
    SnapshotResponse,
)

router = APIRouter()
finance_service = FinanceService()


@router.post("/v1/financial/{startup_id}/analyze")
async def analyze_financials(
    startup_id: str,
    body: AnalyzeRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    guard: Annotated[BoundGuard, Depends(get_guard)],
):
    """Extract financials (through the AI guard) and detect anomalies. If extraction fails,
    nothing is stored — an empty snapshot would hide every anomaly (F02-R-04)."""
    try:
        snapshot, anomalies = await finance_service.analyze(
            startup_id=startup_id,
            document_text=body.text,
            tenant_id=user.tenant_id,
            source_document_id=body.source_document_id,
            db=db,
            llm=guard,
        )
    except Exception as exc:
        await db.rollback()
        if is_model_failure(exc):
            raise guard_http_error(exc) from exc
        raise
    return {
        "snapshot_id": str(snapshot.id),
        "startup_id": startup_id,
        "anomaly_count": len(anomalies),
        "review_required": snapshot.review_required,
        "guard_flags": snapshot.guard_flags_json,
    }


@router.get("/v1/financial/{startup_id}/kpis", response_model=KPIResponse)
async def get_kpis(
    startup_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    stmt = (
        select(FinancialSnapshot)
        .where(
            FinancialSnapshot.startup_id == uuid.UUID(startup_id),
            FinancialSnapshot.tenant_id == user.tenant_id,
        )
        .order_by(desc(FinancialSnapshot.created_at))
        .limit(1)
    )
    result = await db.execute(stmt)
    snapshot = result.scalar_one_or_none()
    if not snapshot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No financial data found")
    return KPIResponse(
        startup_id=str(snapshot.startup_id),
        snapshot_date=snapshot.snapshot_date,
        kpis=snapshot.raw_kpis_json or {},
        created_at=snapshot.created_at,
    )


@router.get("/v1/financial/{startup_id}/runway")
async def get_runway(
    startup_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    scenarios = await finance_service.get_runway_scenarios(startup_id, user.tenant_id, db)
    if not scenarios:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No financial data available for runway analysis",
        )
    return [
        RunwayScenarioResponse(
            name=s.name,
            monthly_burn=s.monthly_burn,
            monthly_revenue_growth=s.monthly_revenue_growth,
            runway_months=s.runway_months,
            end_cash=s.end_cash,
        )
        for s in scenarios
    ]


@router.get("/v1/financial/{startup_id}/anomalies")
async def get_anomalies(
    startup_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    stmt = (
        select(FinancialAnomaly)
        .where(
            FinancialAnomaly.startup_id == uuid.UUID(startup_id),
            FinancialAnomaly.tenant_id == user.tenant_id,
        )
        .order_by(desc(FinancialAnomaly.detected_at))
        .limit(50)
    )
    result = await db.execute(stmt)
    anomalies = result.scalars().all()
    return [
        AnomalyResponse(
            id=str(a.id),
            anomaly_type=a.anomaly_type,
            severity=a.severity,
            description=a.description,
            metric_name=a.metric_name,
            expected_value=a.expected_value,
            actual_value=a.actual_value,
            detected_at=a.detected_at,
        )
        for a in anomalies
    ]


@router.get("/v1/financial/{startup_id}/history", response_model=SnapshotListResponse)
async def get_history(
    startup_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    page: int = 1,
    page_size: int = 20,
):
    from sqlalchemy import func

    base = select(FinancialSnapshot).where(
        FinancialSnapshot.startup_id == uuid.UUID(startup_id),
        FinancialSnapshot.tenant_id == user.tenant_id,
    )
    count_result = await db.execute(select(func.count()).select_from(base.subquery()))
    total = count_result.scalar() or 0

    offset = (max(1, page) - 1) * min(max(1, page_size), 100)
    stmt = base.order_by(desc(FinancialSnapshot.snapshot_date)).offset(offset).limit(page_size)
    result = await db.execute(stmt)
    snapshots = result.scalars().all()

    return SnapshotListResponse(
        items=[
            SnapshotResponse(
                id=str(s.id),
                startup_id=str(s.startup_id),
                snapshot_date=s.snapshot_date,
                arr=s.arr,
                mrr=s.mrr,
                burn_rate=s.burn_rate,
                runway_months=s.runway_months,
                cash_on_hand=s.cash_on_hand,
                cac=s.cac,
                ltv=s.ltv,
                ltv_cac_ratio=s.ltv_cac_ratio,
                gross_margin=s.gross_margin,
                net_revenue_retention=s.net_revenue_retention,
                churn_rate=s.churn_rate,
                burn_multiple=s.burn_multiple,
                headcount=s.headcount,
                created_at=s.created_at,
            )
            for s in snapshots
        ],
        total=total,
    )
