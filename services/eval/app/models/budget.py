"""F29 budget alerts and platform cost (specs F29-NR-11, NR-12). Tenant tables with RLS.

- ``tenant_budgets`` — copy of each tenant's monthly AI budget, kept from
  ``vc.tenant.settings_changed`` events (IAM owns the setting).
- ``budget_alerts`` — one row per tenant, month and threshold (80 / 100) once reached, so each
  alert is sent once per month.
- ``platform_usage_records`` — content-free mirror of every usage record, owned by the PLATFORM
  tenant (``subject_tenant_id`` = the tenant that used it); the platform cost report reads only these.
"""

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class TenantBudget(TenantAwareBase):
    __tablename__ = "tenant_budgets"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_tenant_budgets_tenant"),)

    monthly_budget_usd: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    settings_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class BudgetAlert(TenantAwareBase):
    __tablename__ = "budget_alerts"
    __table_args__ = (UniqueConstraint("tenant_id", "month", "threshold", name="uq_budget_alerts"),)

    month: Mapped[str] = mapped_column(String(7), nullable=False)               # "2026-11" (UTC)
    threshold: Mapped[int] = mapped_column(Integer, nullable=False)             # 80 | 100
    cost_usd: Mapped[float] = mapped_column(Numeric(14, 8), nullable=False)
    budget_usd: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)


class PlatformUsageRecord(TenantAwareBase):
    __tablename__ = "platform_usage_records"
    __table_args__ = (Index("ix_platform_usage_subject_occurred", "subject_tenant_id", "occurred_at"),)

    subject_tenant_id: Mapped[str] = mapped_column(String(255), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    hosting: Mapped[str] = mapped_column(String(16), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    calls: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[float] = mapped_column(Numeric(14, 8), nullable=False, default=0)
