"""Founder plans, quota reservations and billing events (specs F06-NR-01/02/05; design v0.2).

* ``tenant_plans`` — the startup workspace's current plan (RLS, tenant = the workspace). No row → Free.
  Changed only by a verified Stripe event or an audited platform action (F06-R-03).
* ``quota_reservations`` — one unit reserved before an F05 memo is generated; committed when it is
  produced, released when it is refused or fails (F06-R-02). Counted over a rolling 30-day window.
* ``billing_events`` — Stripe event ids already processed (idempotency), owned by the PLATFORM tenant,
  ``subject_tenant_id`` = the workspace (erased with it). No card or payment details anywhere (F06-R-01).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class TenantPlan(TenantAwareBase):
    __tablename__ = "tenant_plans"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_tenant_plans_tenant"),
        CheckConstraint("status IN ('active', 'past_due', 'canceled')", name="ck_tenant_plans_status"),
    )

    plan: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_by: Mapped[str] = mapped_column(String(255), nullable=False)


class QuotaReservation(TenantAwareBase):
    __tablename__ = "quota_reservations"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'committed', 'released')", name="ck_quota_reservations_status"),
        Index("ix_quota_reservations_window", "tenant_id", "action", "created_at"),
    )

    action: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class BillingEvent(TenantAwareBase):
    __tablename__ = "billing_events"
    __table_args__ = (UniqueConstraint("tenant_id", "event_id", name="uq_billing_events_event"),)

    event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    subject_tenant_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
