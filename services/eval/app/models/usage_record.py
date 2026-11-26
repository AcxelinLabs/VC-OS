"""UsageRecord — one model call or paid tool call, per tenant (specs F19-NR-19/20).

Written by the usage consumer from ``vc.llm.usage`` events (shared/llm/usage.py). Content-free:
who / what / how much only — never a prompt, response, query or document text. The row id is the
event id, so a redelivered event is stored once. Weekly reports aggregate these rows
(app/core/usage_report.py); RLS limits every read to the session's tenant.
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class UsageRecord(TenantAwareBase):
    __tablename__ = "usage_records"
    __table_args__ = (Index("ix_usage_records_tenant_occurred", "tenant_id", "occurred_at"),)

    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)            # llm | tool
    purpose: Mapped[str] = mapped_column(String(128), nullable=False)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)          # catalog key
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    hosting: Mapped[str] = mapped_column(String(16), nullable=False)         # api | self-hosted
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cache_write_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    calls: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    cost_usd: Mapped[float] = mapped_column(Numeric(14, 8), nullable=False, default=0)
    decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    escalated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    provisional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    policy_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_sub: Mapped[str | None] = mapped_column(String(255), nullable=True)
    workflow_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
