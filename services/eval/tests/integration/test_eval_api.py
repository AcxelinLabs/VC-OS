"""Integration tests for the Eval service API.

Uses an in-memory SQLite database (via aiosqlite) so tests run without
a real PostgreSQL instance.  The auth middleware is overridden with a
fixed CurrentUser to avoid Keycloak dependency.

Run with:
    pytest tests/integration/ -v
"""

from __future__ import annotations

import uuid
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import get_tenant_db
from shared.llm.guard.deps import get_guard
from shared.models.base import Base
from shared.testing_live import live_guard, require_live

# Import all models so metadata is populated before create_all
from app.models.eval_dataset import EvalDataset  # noqa: F401
from app.models.eval_result import EvalResult  # noqa: F401
from app.models.metric_record import MetricRecord  # noqa: F401
from app.main import create_app

# ---------------------------------------------------------------------------
# Test database — SQLite async in memory
# ---------------------------------------------------------------------------

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture(scope="module")
async def engine():
    eng = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await eng.dispose()


@pytest_asyncio.fixture
async def db_session(engine) -> AsyncGenerator[AsyncSession, None]:
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()


# ---------------------------------------------------------------------------
# Fixed CurrentUser for all tests
# ---------------------------------------------------------------------------

FIXED_USER = CurrentUser(
    sub="user-test-001",
    tenant_id="tenant-acme",
    email="test@acme.vc",
    roles=["analyst"],
    name="Test User",
)


# ---------------------------------------------------------------------------
# FastAPI test client
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def client(engine) -> AsyncGenerator[AsyncClient, None]:
    app: FastAPI = create_app()

    # Override DB dependency
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    # Override auth dependency
    async def override_get_current_user() -> CurrentUser:
        return FIXED_USER

    app.dependency_overrides[get_tenant_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        yield ac


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _sample_dataset_payload(name: str = "Test Dataset") -> dict:
    return {
        "name": name,
        "description": "Golden Q&A set for unit testing",
        "questions": [
            {
                # Grounded in the context word for word: "AUM" is NOT "committed capital", and a
                # strict judge scored the old answer ("manages $200M in AUM") partly unfaithful
                # (0.55 < 0.6 on 2026-11-19) — the fixture, not the judge, was wrong.
                "question": "What is the fund's committed capital?",
                "ground_truth": "The fund has $200M in committed capital.",
                "contexts": ["The fund has $200M in committed capital as of Q4 2024."],
            },
            {
                "question": "What sectors does the fund focus on?",
                "ground_truth": "Enterprise SaaS and fintech.",
                "contexts": [
                    "We invest in enterprise SaaS and fintech companies.",
                    "Our portfolio spans 12 enterprise software companies.",
                ],
            },
        ],
    }


# ---------------------------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_health_endpoint_returns_200(client: AsyncClient):
    """GET /health should return 200 with status=ok."""
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["service"] == "eval"


# ---------------------------------------------------------------------------
# Dataset upload and retrieval
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_upload_dataset_and_retrieve(client: AsyncClient):
    """Upload a dataset via POST /v1/eval/datasets then retrieve it via GET."""
    # Upload
    payload = _sample_dataset_payload("Integration Test Dataset")
    resp = await client.post("/v1/eval/datasets", json=payload)
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["name"] == "Integration Test Dataset"
    assert data["question_count"] == 2
    assert data["tenant_id"] == FIXED_USER.tenant_id
    dataset_id = data["id"]

    # List
    resp_list = await client.get("/v1/eval/datasets")
    assert resp_list.status_code == 200
    datasets = resp_list.json()
    ids = [d["id"] for d in datasets]
    assert dataset_id in ids


@pytest.mark.asyncio
async def test_upload_dataset_minimum_fields(client: AsyncClient):
    """Dataset upload works without optional description field."""
    payload = {
        "name": "Minimal Dataset",
        "questions": [
            {
                "question": "Is the sky blue?",
                "ground_truth": "Yes.",
                "contexts": ["The sky appears blue due to Rayleigh scattering."],
            }
        ],
    }
    resp = await client.post("/v1/eval/datasets", json=payload)
    assert resp.status_code == 201
    assert resp.json()["question_count"] == 1


@pytest.mark.asyncio
async def test_upload_dataset_empty_questions_fails(client: AsyncClient):
    """Dataset with no questions should be rejected with 422."""
    payload = {"name": "Bad Dataset", "questions": []}
    resp = await client.post("/v1/eval/datasets", json=payload)
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Eval run
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_trigger_eval_run_creates_result(client: AsyncClient):
    """POST /v1/eval/run should persist an EvalResult and return scores."""
    # First upload a dataset
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    dataset_payload = _sample_dataset_payload("Eval Run Test Dataset")
    ds_resp = await client.post("/v1/eval/datasets", json=dataset_payload)
    assert ds_resp.status_code == 201
    dataset_id = ds_resp.json()["id"]

    # LIVE: real judges (ANALYSIS → Claude) through the real guard (rule R-EV-08).
    require_live("ANTHROPIC_API_KEY")
    app_ref = client._transport.app  # type: ignore[attr-defined]
    app_ref.dependency_overrides[get_guard] = lambda: live_guard(tenant=FIXED_USER.tenant_id)
    resp = await client.post("/v1/eval/run", json={"dataset_id": dataset_id})

    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["dataset_id"] == dataset_id
    assert data["run_by"] == FIXED_USER.sub
    assert data["tenant_id"] == FIXED_USER.tenant_id
    assert "retrieval_precision" in data
    assert "retrieval_recall" in data
    assert "faithfulness" in data
    assert "answer_relevance" in data
    assert "hallucination_rate" in data
    # ground-truth answers grounded in their contexts → high judge scores, few hallucinations
    assert data["faithfulness"] >= 0.6 and data["answer_relevance"] >= 0.6, data
    assert data["hallucination_rate"] <= 0.5, data

    result_id = data["id"]

    # Verify it appears in list
    list_resp = await client.get("/v1/eval/results")
    assert list_resp.status_code == 200
    result_ids = [r["id"] for r in list_resp.json()["items"]]
    assert result_id in result_ids

    # Retrieve individually
    get_resp = await client.get(f"/v1/eval/results/{result_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == result_id


@pytest.mark.asyncio
async def test_eval_run_unknown_dataset_returns_404(client: AsyncClient):
    """Triggering a run on a non-existent dataset should return 404."""
    resp = await client.post(
        "/v1/eval/run", json={"dataset_id": str(uuid.uuid4())}
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_unknown_result_returns_404(client: AsyncClient):
    """GET /v1/eval/results/{id} for unknown ID should return 404."""
    resp = await client.get(f"/v1/eval/results/{uuid.uuid4()}")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Metrics endpoints
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_metrics_summary_returns_data(client: AsyncClient):
    """GET /v1/metrics/summary should return a valid MetricsSummary response."""
    # First record some metrics
    metric_payload = {
        "service_name": "deal-sourcing",
        "workflow_type": "memo_draft",
        "workflow_id": "wf-integration-001",
        "metric_name": "llm_call",
        "metric_value": 0.0,
        "tokens_in": 1500,
        "tokens_out": 600,
        "latency_ms": 1800.0,
        "model_name": "claude-sonnet-4-6",
    }
    record_resp = await client.post("/v1/metrics/record", json=metric_payload)
    assert record_resp.status_code == 201
    rec_data = record_resp.json()
    assert rec_data["service_name"] == "deal-sourcing"
    assert rec_data["tokens_in"] == 1500

    # Now get summary
    summary_resp = await client.get("/v1/metrics/summary?period_days=30")
    assert summary_resp.status_code == 200
    summary = summary_resp.json()

    assert summary["tenant_id"] == FIXED_USER.tenant_id
    assert summary["period_days"] == 30
    assert isinstance(summary["services"], list)
    assert isinstance(summary["total_cost_usd"], float)

    # Find the deal-sourcing entry
    svc_names = [s["service_name"] for s in summary["services"]]
    assert "deal-sourcing" in svc_names

    ds_summary = next(s for s in summary["services"] if s["service_name"] == "deal-sourcing")
    assert ds_summary["total_tokens_in"] >= 1500
    assert ds_summary["total_cost_usd"] > 0.0


@pytest.mark.asyncio
async def test_metrics_record_and_list(client: AsyncClient):
    """POST /v1/metrics/record creates a record retrievable in summary."""
    payload = {
        "service_name": "portfolio",
        "workflow_type": "risk_review",
        "workflow_id": "wf-risk-042",
        "metric_name": "llm_call",
        "metric_value": 1.2,
        "tokens_in": 2000,
        "tokens_out": 800,
        "latency_ms": 2500.0,
        "model_name": "claude-opus-4-6",
    }
    resp = await client.post("/v1/metrics/record", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert "id" in data
    assert data["model_name"] == "claude-opus-4-6"


# ---------------------------------------------------------------------------
# Prometheus metrics endpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_metrics_endpoint_exposed(client: AsyncClient):
    """GET /metrics should return Prometheus exposition format."""
    resp = await client.get("/metrics")
    assert resp.status_code == 200
    # Prometheus metrics are plain text
    assert "text/plain" in resp.headers.get("content-type", "")


@pytest.mark.asyncio
async def test_eval_run_rejects_rag_endpoint_not_on_allow_list(client: AsyncClient, monkeypatch):
    """SSRF fix: the runner may only call operator-configured RAG endpoints."""
    monkeypatch.setenv("EVAL_RAG_ENDPOINTS", "http://rag:8000/v1/eval-answer")
    ds = await client.post("/v1/eval/datasets", json=_sample_dataset_payload("SSRF Dataset"))
    for url in ("http://169.254.169.254/latest/meta-data", "http://internal-admin:8080/"):
        resp = await client.post("/v1/eval/run", json={"dataset_id": ds.json()["id"], "rag_endpoint": url})
        assert resp.status_code == 400, url
