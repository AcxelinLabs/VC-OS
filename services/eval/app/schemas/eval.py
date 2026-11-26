"""Pydantic schemas for the Eval service API.

All request/response models live here. The schemas are intentionally
kept separate from the SQLAlchemy models so that API shape changes
do not require schema migrations.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Dataset schemas
# ---------------------------------------------------------------------------


class QuestionItem(BaseModel):
    """A single golden Q&A item in a dataset."""

    question: str = Field(..., min_length=1, description="The evaluation question")
    ground_truth: str = Field(..., min_length=1, description="Expected correct answer")
    contexts: list[str] = Field(
        default_factory=list,
        description="Relevant source chunks that should be retrieved",
    )

    @field_validator("contexts")
    @classmethod
    def contexts_not_empty_strings(cls, v: list[str]) -> list[str]:
        return [c for c in v if c.strip()]


class EvalDatasetCreate(BaseModel):
    """Request body for POST /v1/eval/datasets."""

    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(None, max_length=1000)
    questions: list[QuestionItem] = Field(..., min_length=1)


class EvalDatasetRead(BaseModel):
    """Response for a single dataset."""

    id: uuid.UUID
    tenant_id: str
    name: str
    description: str | None
    question_count: int
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Eval run schemas
# ---------------------------------------------------------------------------


class EvalRunRequest(BaseModel):
    """Request body for POST /v1/eval/run."""

    dataset_id: uuid.UUID = Field(..., description="ID of the dataset to evaluate")
    # Optional: if provided, each question will be answered by this RAG pipeline.
    # If omitted, questions must already have 'answer' and 'retrieved_contexts' set.
    rag_endpoint: str | None = Field(
        None,
        description=(
            "HTTP endpoint that accepts {question, contexts} and returns {answer, "
            "retrieved_contexts}. If omitted, 'answer' and 'retrieved_contexts' "
            "must be present in each QuestionItem."
        ),
    )


class EvalResultRead(BaseModel):
    """Response for a single eval result."""

    id: uuid.UUID
    tenant_id: str
    dataset_id: uuid.UUID
    run_by: str
    retrieval_precision: float | None
    retrieval_recall: float | None
    faithfulness: float | None
    answer_relevance: float | None
    hallucination_rate: float | None
    raw_results: list[dict[str, Any]] | None = Field(
        None,
        description="Per-question breakdown of all scores",
    )
    created_at: datetime

    model_config = {"from_attributes": True}


class PaginatedEvalResults(BaseModel):
    """Paginated list of eval results."""

    items: list[EvalResultRead]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# Metric schemas
# ---------------------------------------------------------------------------


class MetricRecordCreate(BaseModel):
    """Request body for POST /v1/metrics/record."""

    service_name: str = Field(..., max_length=128)
    workflow_type: str = Field(..., max_length=128)
    workflow_id: str = Field(..., max_length=255)
    metric_name: str = Field(..., max_length=128)
    metric_value: float = Field(0.0)
    tokens_in: int | None = None
    tokens_out: int | None = None
    latency_ms: float | None = None
    model_name: str | None = Field(None, max_length=128)


class MetricRecordRead(BaseModel):
    """Response for a single metric record."""

    id: uuid.UUID
    tenant_id: str
    service_name: str
    workflow_type: str
    workflow_id: str
    metric_name: str
    metric_value: float
    tokens_in: int | None
    tokens_out: int | None
    latency_ms: float | None
    model_name: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ServiceMetricsSummary(BaseModel):
    """Cost/latency/quality summary for one service."""

    service_name: str
    total_calls: int
    total_tokens_in: int
    total_tokens_out: int
    total_cost_usd: float
    unpriced_calls: int = 0  # calls whose model is not in the F19 catalog (cost unknown)
    avg_latency_ms: float | None
    p95_latency_ms: float | None


class MetricsSummary(BaseModel):
    """Response for GET /v1/metrics/summary."""

    tenant_id: str
    period_days: int
    services: list[ServiceMetricsSummary]
    total_cost_usd: float
    avg_faithfulness: float | None
    avg_answer_relevance: float | None
    avg_hallucination_rate: float | None


# ---------------------------------------------------------------------------
# Hallucination check schemas (used internally and exposed for direct calls)
# ---------------------------------------------------------------------------


class HallucinationCheckRequest(BaseModel):
    """Request body for a single hallucination check."""

    claim: str = Field(..., min_length=1)
    source_chunks: list[str] = Field(..., min_length=1)


class HallucinationCheckResult(BaseModel):
    """Result of a single hallucination check."""

    supported: bool
    confidence: float = Field(..., ge=0.0, le=1.0)
    claim: str
