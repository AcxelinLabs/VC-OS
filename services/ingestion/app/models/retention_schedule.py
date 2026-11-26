"""Retention schedule (specs F29-NR-16).

Rows belong to the PLATFORM tenant (``tenant_id = PLATFORM_TENANT_ID``); ``subject_tenant_id`` is
the tenant whose documents expire after ``retention_days``. Kept from ``vc.tenant.settings_changed``
so the retention job can find the tenants with a retention period in a platform session, without
any cross-tenant read. Erased with the subject tenant (``PLATFORM_SUBJECT_TABLES``).
"""

from sqlalchemy import Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class RetentionSchedule(TenantAwareBase):
    __tablename__ = "retention_schedules"
    __table_args__ = (UniqueConstraint("tenant_id", "subject_tenant_id", name="uq_retention_schedules_subject"),)

    subject_tenant_id: Mapped[str] = mapped_column(String(255), nullable=False)
    retention_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    settings_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
