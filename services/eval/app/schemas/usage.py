"""Response schemas for the tenant usage API (F19-NR-20). Content-free figures only."""

from datetime import datetime

from pydantic import BaseModel


class UsageLine(BaseModel):
    key: str                    # catalog model / tool key, or the purpose
    calls: int
    input_tokens: int
    output_tokens: int
    cache_write_tokens: int
    cache_read_tokens: int
    cost_usd: float


class UsageWeek(BaseModel):
    week: str                   # ISO week, e.g. "2026-W47"
    week_start: datetime        # Monday 00:00 UTC
    in_progress: bool           # the current week (figures still growing)
    commercial_llm_cost_usd: float
    tool_cost_usd: float
    total_cost_usd: float
    llm_calls: int
    tool_calls: int
    escalations: int
    by_model: list[UsageLine]
    by_purpose: list[UsageLine]


class WeeklyUsageReport(BaseModel):
    tenant_id: str
    currency: str
    price_catalog_version: str  # config/llm/models.yaml version the prices come from
    weeks: list[UsageWeek]
