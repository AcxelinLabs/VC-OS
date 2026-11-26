"""API router for the Eval service.

Endpoints
---------
POST /v1/eval/run              Trigger an eval run against a dataset
GET  /v1/eval/results          List eval results (paginated)
GET  /v1/eval/results/{id}     Get a specific result with all scores
POST /v1/eval/datasets         Upload a golden Q&A dataset (JSON)
GET  /v1/eval/datasets         List datasets owned by the tenant
GET  /v1/metrics/summary       Cost, latency and quality summary
POST /v1/metrics/record        Record a metric event (called by other services)
"""

from __future__ import annotations

import json
import os
import uuid
from typing import Annotated

import httpx
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import get_tenant_db
from shared.llm.guard import BoundGuard
from shared.llm.guard.deps import get_guard, guard_http_error, is_model_failure
from shared.utils.logging import get_logger

from app.core.cost_tracker import aggregate_cost_summary
from app.core.eval_runner import EvalRunConfig, run_eval
from app.models.eval_dataset import EvalDataset
from app.models.eval_result import EvalResult
from app.models.metric_record import MetricRecord
from app.schemas.eval import (
    EvalDatasetCreate,
    EvalDatasetRead,
    EvalResultRead,
    EvalRunRequest,
    MetricRecordCreate,
    MetricRecordRead,
    MetricsSummary,
    PaginatedEvalResults,
    ServiceMetricsSummary,
)

logger = get_logger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def _dataset_to_read(ds: EvalDataset) -> EvalDatasetRead:
    questions = json.loads(ds.questions_json) if ds.questions_json else []
    return EvalDatasetRead(
        id=ds.id,
        tenant_id=ds.tenant_id,
        name=ds.name,
        description=ds.description,
        question_count=len(questions),
        created_at=ds.created_at,
    )


def _result_to_read(res: EvalResult) -> EvalResultRead:
    raw: list[dict] | None = None
    if res.raw_results_json:
        try:
            raw = json.loads(res.raw_results_json)
        except json.JSONDecodeError:
            raw = None
    return EvalResultRead(
        id=res.id,
        tenant_id=res.tenant_id,
        dataset_id=res.dataset_id,
        run_by=res.run_by,
        retrieval_precision=res.retrieval_precision,
        retrieval_recall=res.retrieval_recall,
        faithfulness=res.faithfulness,
        answer_relevance=res.answer_relevance,
        hallucination_rate=res.hallucination_rate,
        raw_results=raw,
        created_at=res.created_at,
    )


# ---------------------------------------------------------------------------
# Dataset endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/v1/eval/datasets",
    response_model=EvalDatasetRead,
    status_code=status.HTTP_201_CREATED,
    tags=["datasets"],
)
async def upload_dataset(
    body: EvalDatasetCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> EvalDatasetRead:
    """Upload a golden Q&A dataset for evaluation."""
    questions_json = json.dumps([q.model_dump() for q in body.questions])
    dataset = EvalDataset(
        tenant_id=user.tenant_id,
        name=body.name,
        description=body.description,
        questions_json=questions_json,
    )
    db.add(dataset)
    await db.flush()
    logger.info(
        "dataset_created",
        dataset_id=str(dataset.id),
        name=body.name,
        question_count=len(body.questions),
        tenant=user.tenant_id,
    )
    return _dataset_to_read(dataset)


@router.get(
    "/v1/eval/datasets",
    response_model=list[EvalDatasetRead],
    tags=["datasets"],
)
async def list_datasets(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> list[EvalDatasetRead]:
    """List all datasets owned by the current tenant."""
    offset = (page - 1) * page_size
    result = await db.execute(
        select(EvalDataset)
        .where(EvalDataset.tenant_id == user.tenant_id)
        .order_by(EvalDataset.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    datasets = result.scalars().all()
    return [_dataset_to_read(ds) for ds in datasets]


# ---------------------------------------------------------------------------
# Eval run endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/v1/eval/run",
    response_model=EvalResultRead,
    status_code=status.HTTP_201_CREATED,
    tags=["eval"],
)
async def trigger_eval_run(
    body: EvalRunRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    guard: Annotated[BoundGuard, Depends(get_guard)],
) -> EvalResultRead:
    """Trigger an evaluation run against a golden dataset.

    Judge calls go through the AI guard (F02). ``rag_endpoint`` must be on the operator
    allow-list ``EVAL_RAG_ENDPOINTS`` (comma-separated URLs) — previously any URL from the
    request body was POSTed to (server-side request forgery). If any judgment fails, the run
    fails and nothing is stored (no made-up scores).
    """
    if body.rag_endpoint and body.rag_endpoint not in _allowed_rag_endpoints():
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "rag_endpoint is not an allowed endpoint (EVAL_RAG_ENDPOINTS)")
    # Verify dataset belongs to this tenant
    ds_result = await db.execute(
        select(EvalDataset).where(
            EvalDataset.id == body.dataset_id,
            EvalDataset.tenant_id == user.tenant_id,
        )
    )
    if ds_result.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset {body.dataset_id} not found",
        )

    config = EvalRunConfig(
        dataset_id=body.dataset_id,
        tenant_id=user.tenant_id,
        run_by=user.sub,
        rag_endpoint=body.rag_endpoint,
        llm=guard,
    )

    logger.info(
        "eval_run_triggered",
        dataset_id=str(body.dataset_id),
        user=user.sub,
        tenant=user.tenant_id,
    )

    try:
        result = await run_eval(db, config)
    except Exception as exc:
        await db.rollback()
        if is_model_failure(exc):
            raise guard_http_error(exc) from exc
        if isinstance(exc, httpx.HTTPError):
            raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                                "The RAG endpoint failed; the eval run was not stored.") from exc
        raise
    return _result_to_read(result)


def _allowed_rag_endpoints() -> set[str]:
    return {u.strip() for u in os.getenv("EVAL_RAG_ENDPOINTS", "").split(",") if u.strip()}


@router.get(
    "/v1/eval/results",
    response_model=PaginatedEvalResults,
    tags=["eval"],
)
async def list_eval_results(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    dataset_id: uuid.UUID | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> PaginatedEvalResults:
    """List eval results for the current tenant, optionally filtered by dataset."""
    filters = [EvalResult.tenant_id == user.tenant_id]
    if dataset_id is not None:
        filters.append(EvalResult.dataset_id == dataset_id)

    count_result = await db.execute(
        select(func.count()).select_from(EvalResult).where(*filters)
    )
    total = count_result.scalar_one()

    offset = (page - 1) * page_size
    rows_result = await db.execute(
        select(EvalResult)
        .where(*filters)
        .order_by(EvalResult.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    rows = rows_result.scalars().all()

    return PaginatedEvalResults(
        items=[_result_to_read(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/v1/eval/results/{result_id}",
    response_model=EvalResultRead,
    tags=["eval"],
)
async def get_eval_result(
    result_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> EvalResultRead:
    """Retrieve a specific eval result including per-question scores."""
    row_result = await db.execute(
        select(EvalResult).where(
            EvalResult.id == result_id,
            EvalResult.tenant_id == user.tenant_id,
        )
    )
    row = row_result.scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"EvalResult {result_id} not found",
        )
    return _result_to_read(row)


# ---------------------------------------------------------------------------
# Metrics endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/v1/metrics/record",
    response_model=MetricRecordRead,
    status_code=status.HTTP_201_CREATED,
    tags=["metrics"],
)
async def record_metric(
    body: MetricRecordCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> MetricRecordRead:
    """Record a metric event emitted by any VC-OS service.

    Called by other services (deal-sourcing, portfolio, IAM, etc.) to push
    LLM cost, latency, and quality signals into the central observability store.
    """
    record = MetricRecord(
        tenant_id=user.tenant_id,
        service_name=body.service_name,
        workflow_type=body.workflow_type,
        workflow_id=body.workflow_id,
        metric_name=body.metric_name,
        metric_value=body.metric_value,
        tokens_in=body.tokens_in,
        tokens_out=body.tokens_out,
        latency_ms=body.latency_ms,
        model_name=body.model_name,
    )
    db.add(record)
    await db.flush()
    return MetricRecordRead.model_validate(record)


@router.get(
    "/v1/metrics/summary",
    response_model=MetricsSummary,
    tags=["metrics"],
)
async def metrics_summary(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    period_days: int = Query(30, ge=1, le=365, description="Lookback window in days"),
) -> MetricsSummary:
    """Return aggregated cost, latency, and quality metrics for the tenant."""
    from datetime import datetime, timedelta, timezone

    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=period_days)

    # Metric records for cost/latency
    metric_rows_result = await db.execute(
        select(MetricRecord).where(
            MetricRecord.tenant_id == user.tenant_id,
            MetricRecord.created_at >= cutoff,
        )
    )
    metric_rows = metric_rows_result.scalars().all()
    cost_summary = aggregate_cost_summary(metric_rows)

    # Eval results for quality scores
    eval_rows_result = await db.execute(
        select(EvalResult).where(
            EvalResult.tenant_id == user.tenant_id,
            EvalResult.created_at >= cutoff,
        )
    )
    eval_rows = eval_rows_result.scalars().all()

    def _safe_mean(values: list[float]) -> float | None:
        clean = [v for v in values if v is not None]
        return float(np.mean(clean)) if clean else None

    avg_faithfulness = _safe_mean(
        [r.faithfulness for r in eval_rows if r.faithfulness is not None]
    )
    avg_answer_relevance = _safe_mean(
        [r.answer_relevance for r in eval_rows if r.answer_relevance is not None]
    )
    avg_hallucination = _safe_mean(
        [r.hallucination_rate for r in eval_rows if r.hallucination_rate is not None]
    )

    service_summaries: list[ServiceMetricsSummary] = []
    for svc_name, svc in cost_summary.services.items():
        service_summaries.append(
            ServiceMetricsSummary(
                service_name=svc_name,
                total_calls=svc.total_calls,
                total_tokens_in=svc.total_tokens_in,
                total_tokens_out=svc.total_tokens_out,
                total_cost_usd=round(svc.total_cost_usd, 6),
                unpriced_calls=svc.unpriced_calls,
                avg_latency_ms=svc.avg_latency_ms,
                p95_latency_ms=svc.p95_latency_ms,
            )
        )

    return MetricsSummary(
        tenant_id=user.tenant_id,
        period_days=period_days,
        services=service_summaries,
        total_cost_usd=round(cost_summary.total_cost_usd, 6),
        avg_faithfulness=avg_faithfulness,
        avg_answer_relevance=avg_answer_relevance,
        avg_hallucination_rate=avg_hallucination,
    )
