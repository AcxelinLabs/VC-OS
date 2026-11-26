"""F29 administration console tables (specs F29-NR-01, 07, 08). All tenant tables with RLS.

- ``platform_tenants`` — the tenant registry. Rows belong to the PLATFORM tenant
  (``tenant_id = PLATFORM_TENANT_ID``); ``subject_tenant_id`` is the registered tenant. Platform
  sessions are bound to the platform tenant, so RLS shows them the registry and no tenant session
  can see it. Metadata only.
- ``tenant_settings`` — one row per tenant (``tenant_id`` = that tenant).
- ``notifications`` — in-app notifications addressed to a user (``recipient_sub``) or to a role
  (``recipient_role``) of the tenant; fixed template titles, no document or model content.
- ``notification_reads`` — per-user read marks (a role notification is read per user).
"""

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Index, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class PlatformTenant(TenantAwareBase):
    __tablename__ = "platform_tenants"
    __table_args__ = (UniqueConstraint("tenant_id", "subject_tenant_id", name="uq_platform_tenants_subject"),)

    subject_tenant_id: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    tenant_class: Mapped[str] = mapped_column(String(16), nullable=False)       # vc_firm | startup
    plan: Mapped[str] = mapped_column(String(32), nullable=False, default="standard")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")   # active | suspended
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)
    # users disabled BY a suspension (re-enabled on reactivation; users an admin disabled stay disabled)
    suspended_user_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)


class TenantSettings(TenantAwareBase):
    __tablename__ = "tenant_settings"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_tenant_settings_tenant"),)

    ai_policy: Mapped[str] = mapped_column(String(32), nullable=False, default="default")   # default | self_hosted_only
    retention_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    web_research_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    monthly_budget_usd: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_by: Mapped[str] = mapped_column(String(255), nullable=False)


class Notification(TenantAwareBase):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_tenant_created", "tenant_id", "created_at"),)

    recipient_sub: Mapped[str | None] = mapped_column(String(255), nullable=True)
    recipient_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    kind: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    link: Mapped[str | None] = mapped_column(String(512), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(255), nullable=True)


class NotificationRead(TenantAwareBase):
    __tablename__ = "notification_reads"
    __table_args__ = (UniqueConstraint("tenant_id", "notification_id", "user_sub", name="uq_notification_reads"),)

    notification_id: Mapped[str] = mapped_column(String(64), nullable=False)
    user_sub: Mapped[str] = mapped_column(String(255), nullable=False)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
