"""Unit tests for the cost tracker module.

Tests cover:
- cost calculation per model
- summary aggregation across multiple metric records
- p95 latency calculation
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
import uuid

import pytest

from app.core.cost_tracker import (
    ServiceCostSummary,
    aggregate_cost_summary,
    calculate_cost,
)


# ---------------------------------------------------------------------------
# Fake MetricRecord for testing (avoids DB dependency)
# ---------------------------------------------------------------------------


@dataclass
class FakeMetricRecord:
    """Minimal stand-in for the MetricRecord ORM model."""

    id: uuid.UUID = field(default_factory=uuid.uuid4)
    tenant_id: str = "tenant-test"
    service_name: str = "test-service"
    workflow_type: str = "test-workflow"
    workflow_id: str = "wf-001"
    metric_name: str = "llm_call"
    metric_value: float = 0.0
    tokens_in: Optional[int] = None
    tokens_out: Optional[int] = None
    latency_ms: Optional[float] = None
    model_name: Optional[str] = None
    created_at: datetime = field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )


# ---------------------------------------------------------------------------
# Token cost calculation
# ---------------------------------------------------------------------------


def test_token_cost_calculation_sonnet():
    """Catalog price for sonnet-4-6: $3 / $15 per million tokens (platform.claude.com pricing)."""
    cost = calculate_cost("claude-sonnet-4-6", tokens_in=1000, tokens_out=1000)
    assert cost == pytest.approx(0.003 + 0.015, abs=1e-9)


def test_catalog_key_and_bare_model_id_price_the_same():
    assert calculate_cost("anthropic:claude-sonnet-4-6", 1000, 1000) == calculate_cost("claude-sonnet-4-6", 1000, 1000)


def test_token_cost_calculation_opus():
    """Catalog price for opus-4-6: $5 / $25 per million tokens."""
    cost = calculate_cost("claude-opus-4-6", tokens_in=1000, tokens_out=1000)
    assert cost == pytest.approx(0.005 + 0.025, abs=1e-9)


def test_token_cost_calculation_free_local_model():
    """Self-hosted models (Ollama) cost nothing per token."""
    assert calculate_cost("llama3.2", tokens_in=10000, tokens_out=10000) == pytest.approx(0.0)
    assert calculate_cost("ollama", tokens_in=10000, tokens_out=10000) == pytest.approx(0.0)


def test_unknown_model_is_not_priced_with_a_guess():
    """A model outside the catalog (e.g. the invalid id claude-haiku-3-5) is reported unpriced."""
    assert calculate_cost("claude-haiku-3-5", tokens_in=1000, tokens_out=1000) is None
    assert calculate_cost("gpt-999-turbo", tokens_in=1000, tokens_out=1000) is None


def test_cost_zero_tokens():
    """Zero tokens produce zero cost regardless of model."""
    assert calculate_cost("claude-opus-4-6", 0, 0) == pytest.approx(0.0)


def test_long_prompt_tier_applies_above_its_threshold():
    """haiku-5-5 prompts over 100k tokens are billed at $0.50 / $2.50 per million."""
    assert calculate_cost("claude-haiku-5-5", 100_000, 0) == pytest.approx(0.01)
    assert calculate_cost("claude-haiku-5-5", 1_000_000, 500_000) == pytest.approx(0.50 + 1.25)


def test_unpriced_calls_are_counted_not_hidden():
    records = [FakeMetricRecord(service_name="s", tokens_in=10, tokens_out=10, model_name="claude-haiku-3-5"),
               FakeMetricRecord(service_name="s", tokens_in=1000, tokens_out=1000, model_name="claude-sonnet-4-6")]
    summary = aggregate_cost_summary(records)
    assert summary.unpriced_calls == 1
    assert summary.total_cost_usd == pytest.approx(0.018)


# ---------------------------------------------------------------------------
# Cost summary aggregation
# ---------------------------------------------------------------------------


def test_cost_record_stored():
    """A single llm_call record is reflected in the summary."""
    record = FakeMetricRecord(
        service_name="deal-sourcing",
        metric_name="llm_call",
        tokens_in=500,
        tokens_out=200,
        model_name="claude-sonnet-4-6",
        latency_ms=1200.0,
    )
    summary = aggregate_cost_summary([record])
    assert "deal-sourcing" in summary.services
    svc = summary.services["deal-sourcing"]
    assert svc.total_calls == 1
    assert svc.total_tokens_in == 500
    assert svc.total_tokens_out == 200
    assert svc.total_cost_usd > 0.0
    assert svc.avg_latency_ms == pytest.approx(1200.0)


def test_cost_summary_aggregates_by_service():
    """Records from different services are grouped independently."""
    records = [
        FakeMetricRecord(
            service_name="deal-sourcing",
            metric_name="llm_call",
            tokens_in=1000,
            tokens_out=500,
            model_name="claude-sonnet-4-6",
        ),
        FakeMetricRecord(
            service_name="portfolio",
            metric_name="llm_call",
            tokens_in=2000,
            tokens_out=1000,
            model_name="claude-opus-4-6",
        ),
        FakeMetricRecord(
            service_name="deal-sourcing",
            metric_name="llm_call",
            tokens_in=300,
            tokens_out=100,
            model_name="claude-sonnet-4-6",
        ),
    ]
    summary = aggregate_cost_summary(records)
    assert len(summary.services) == 2

    ds = summary.services["deal-sourcing"]
    assert ds.total_calls == 2
    assert ds.total_tokens_in == 1300
    assert ds.total_tokens_out == 600

    port = summary.services["portfolio"]
    assert port.total_calls == 1
    assert port.total_tokens_in == 2000

    assert summary.total_cost_usd == pytest.approx(
        ds.total_cost_usd + port.total_cost_usd, abs=1e-8
    )


def test_non_llm_call_metrics_excluded_from_cost():
    """Records with metric_name != 'llm_call' don't contribute to token cost."""
    records = [
        FakeMetricRecord(
            service_name="ingestion",
            metric_name="parse_latency",  # not an LLM call
            tokens_in=None,
            tokens_out=None,
            model_name=None,
            latency_ms=45.0,
        )
    ]
    summary = aggregate_cost_summary(records)
    svc = summary.services["ingestion"]
    assert svc.total_cost_usd == pytest.approx(0.0)
    assert svc.total_calls == 1
    assert svc.latencies_ms == [45.0]


def test_p95_latency_computed_correctly():
    """P95 latency should be the 95th-percentile of the observed values."""
    latencies = list(range(10, 110, 10))  # [10, 20, ..., 100] — 10 items
    records = [
        FakeMetricRecord(
            service_name="svc",
            metric_name="llm_call",
            tokens_in=100,
            tokens_out=50,
            model_name="claude-sonnet-4-6",
            latency_ms=float(lat),
        )
        for lat in latencies
    ]
    summary = aggregate_cost_summary(records)
    svc = summary.services["svc"]
    # p95 of [10,20,30,40,50,60,70,80,90,100] at index max(0, int(10*0.95)-1) = 8 => 90
    assert svc.p95_latency_ms == pytest.approx(90.0)


def test_empty_records_returns_empty_summary():
    """No records produce an empty summary with zero total cost."""
    summary = aggregate_cost_summary([])
    assert summary.services == {}
    assert summary.total_cost_usd == pytest.approx(0.0)


def test_service_cost_summary_no_latencies():
    """ServiceCostSummary with no latencies returns None for latency stats."""
    svc = ServiceCostSummary(service_name="empty")
    assert svc.avg_latency_ms is None
    assert svc.p95_latency_ms is None
