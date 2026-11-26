"""Token cost aggregation for MetricRecord rows.

Prices come from the F19 model catalog (``config/llm/models.yaml``), which records each price
with its source (F19-NR-01/19) — no prices or model ids are kept in this module.

  - model_price()         — catalog entry for a recorded model name (catalog key or bare model id)
  - calculate_cost()      — USD cost of one call, or ``None`` when the model is not in the catalog
  - CostSummary           — aggregate summary grouped by service
  - aggregate_cost_summary() — build a CostSummary from MetricRecord rows

A model that is not in the catalog is never priced with a guessed rate: its calls are counted
as ``unpriced_calls`` so the summary shows that part of the spend is unknown.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from shared.llm.catalog import CatalogModel, catalog


def model_price(model_name: str) -> CatalogModel | None:
    """The catalog entry for *model_name* (``provider:model`` key or the bare provider model id)."""
    if not model_name:
        return None
    cat = catalog()
    for m in cat.models:
        if model_name in (m.key, m.model):
            return m
    return None


def calculate_cost(model_name: str, tokens_in: int, tokens_out: int,
                   cache_write_tokens: int = 0, cache_read_tokens: int = 0) -> float | None:
    """USD cost for one LLM call from catalog prices; ``None`` if the model is not priced.

    A bare ``"ollama"`` provider name (older records) is a self-hosted call and costs 0.
    """
    if model_name == "ollama":
        return 0.0
    m = model_price(model_name)
    if m is None:
        return None
    return round(m.cost_usd(tokens_in, tokens_out, cache_write_tokens, cache_read_tokens), 8)


# ---------------------------------------------------------------------------
# Aggregation helpers
# ---------------------------------------------------------------------------


@dataclass
class ServiceCostSummary:
    """Cost and usage aggregates for one service."""

    service_name: str
    total_calls: int = 0
    total_tokens_in: int = 0
    total_tokens_out: int = 0
    total_cost_usd: float = 0.0
    unpriced_calls: int = 0
    latencies_ms: list[float] = field(default_factory=list, repr=False)

    @property
    def avg_latency_ms(self) -> float | None:
        if not self.latencies_ms:
            return None
        return sum(self.latencies_ms) / len(self.latencies_ms)

    @property
    def p95_latency_ms(self) -> float | None:
        if not self.latencies_ms:
            return None
        sorted_lats = sorted(self.latencies_ms)
        idx = max(0, int(len(sorted_lats) * 0.95) - 1)
        return sorted_lats[idx]


@dataclass
class CostSummary:
    """Aggregated cost summary across all services for a tenant/period."""

    services: dict[str, ServiceCostSummary] = field(default_factory=dict)

    @property
    def total_cost_usd(self) -> float:
        return sum(s.total_cost_usd for s in self.services.values())

    @property
    def unpriced_calls(self) -> int:
        return sum(s.unpriced_calls for s in self.services.values())

    def get_or_create(self, service_name: str) -> ServiceCostSummary:
        if service_name not in self.services:
            self.services[service_name] = ServiceCostSummary(service_name=service_name)
        return self.services[service_name]


def aggregate_cost_summary(records: Sequence) -> CostSummary:
    """Build a CostSummary from an iterable of MetricRecord ORM objects.

    Only records with metric_name == "llm_call" contribute to cost totals.
    All records contribute to latency stats.
    """
    summary = CostSummary()

    for rec in records:
        svc = summary.get_or_create(rec.service_name)
        svc.total_calls += 1

        if rec.latency_ms is not None:
            svc.latencies_ms.append(rec.latency_ms)

        if rec.metric_name == "llm_call":
            tokens_in = rec.tokens_in or 0
            tokens_out = rec.tokens_out or 0
            svc.total_tokens_in += tokens_in
            svc.total_tokens_out += tokens_out
            cost = calculate_cost(rec.model_name or "", tokens_in, tokens_out)
            if cost is None:
                svc.unpriced_calls += 1
            else:
                svc.total_cost_usd += cost

    return summary
