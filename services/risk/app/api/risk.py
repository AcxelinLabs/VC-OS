import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.middleware import CurrentUser, deny_startup_sandbox, get_current_user
from shared.db.session import get_tenant_db
from shared.llm.guard import BoundGuard
from shared.llm.guard.deps import get_guard, guard_http_error, is_model_failure

from app.core.adverse_event_detector import WebSearchUnavailable
from app.core.risk_service import RiskService
from app.models.risk_assessment import RiskAssessment
from app.models.risk_flag import RiskFlag
from app.schemas.risk import RiskAssessmentCreate, RiskFlagRead

# VC-firm-only service: startup-sandbox tenants get 403 on every route (F01-T12, NR-11).
router = APIRouter(dependencies=[Depends(deny_startup_sandbox)])
risk_service = RiskService()


@router.post("/v1/risk/{startup_id}/analyze")
async def analyze_risk(
    startup_id: str,
    body: RiskAssessmentCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    guard: Annotated[BoundGuard, Depends(get_guard)],
):
    """Run a risk assessment. Model calls go through the AI guard (F02); if any analysis
    fails (model error, invalid output twice, blocked content), nothing is stored."""
    try:
        assessment = await risk_service.analyze(
            startup_id=startup_id,
            tenant_id=user.tenant_id,
            documents_text=body.documents_text,
            cap_table_data=body.cap_table_data,
            founder_names=body.founder_names,
            db=db,
            llm=guard,
            assessed_by=user.sub,
        )
    except WebSearchUnavailable as exc:
        await db.rollback()
        if exc.status == "unavailable:disabled":          # F29-NR-15: a workspace setting, not an outage
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "Web research is turned off in this workspace's settings, so adverse-event "
                                "screening cannot run; nothing was saved. An admin can turn it on in Workspace settings.") from exc
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            f"Web search is unavailable ({exc.status}), so adverse-event screening did not run; "
                            "nothing was saved.") from exc
    except Exception as exc:
        await db.rollback()
        if is_model_failure(exc):
            raise guard_http_error(exc) from exc
        raise
    return {
        "assessment_id": str(assessment.id),
        "startup_id": startup_id,
        "overall_risk_level": assessment.overall_risk_level,
        "flag_count": len(assessment.risk_flags_json or []),
        "review_required": assessment.review_required,
        "guard_flags": assessment.guard_flags_json,
    }


@router.get("/v1/risk/{startup_id}/flags")
async def get_flags(
    startup_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    stmt = (
        select(RiskFlag)
        .where(
            RiskFlag.startup_id == uuid.UUID(startup_id),
            RiskFlag.tenant_id == user.tenant_id,
        )
        .order_by(desc(RiskFlag.created_at))
        .limit(50)
    )
    result = await db.execute(stmt)
    flags = result.scalars().all()
    return [
        RiskFlagRead(
            id=str(f.id),
            flag_type=f.flag_type,
            severity=f.severity,
            title=f.title,
            description=f.description,
            source_document=f.source_document,
            remediation=f.remediation,
            resolved=f.resolved,
            created_at=f.created_at,
        )
        for f in flags
    ]


@router.get("/v1/risk/{startup_id}/contracts")
async def get_contracts(
    startup_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    stmt = (
        select(RiskAssessment)
        .where(
            RiskAssessment.startup_id == uuid.UUID(startup_id),
            RiskAssessment.tenant_id == user.tenant_id,
        )
        .order_by(desc(RiskAssessment.created_at))
        .limit(1)
    )
    result = await db.execute(stmt)
    assessment = result.scalar_one_or_none()
    if not assessment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No risk assessment found")
    return assessment.contract_analysis_json or []


@router.get("/v1/risk/{startup_id}/compliance")
async def get_compliance(
    startup_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    stmt = (
        select(RiskAssessment)
        .where(
            RiskAssessment.startup_id == uuid.UUID(startup_id),
            RiskAssessment.tenant_id == user.tenant_id,
        )
        .order_by(desc(RiskAssessment.created_at))
        .limit(1)
    )
    result = await db.execute(stmt)
    assessment = result.scalar_one_or_none()
    if not assessment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No risk assessment found")
    return assessment.compliance_checklist_json or {}
