from sqlalchemy import Boolean, Column, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSON, UUID

from shared.models.base import TenantAwareBase


class WatchlistConfig(TenantAwareBase):
    __tablename__ = "watchlist_configs"
    # One config per startup *per tenant*. Until 2026-11-15 startup_id was unique across all
    # tenants, so under RLS another tenant's insert for the same id failed on a row it cannot
    # see — a cross-tenant existence oracle (F01-T05).
    __table_args__ = (UniqueConstraint("tenant_id", "startup_id", name="uq_watchlist_tenant_startup"),)

    startup_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    alert_thresholds_json = Column(JSON, nullable=False)
    monitoring_frequency = Column(String(16), nullable=False, default="weekly")  # daily, weekly, monthly
    notify_roles = Column(JSON, nullable=False, default=list)  # JSON list of roles to notify
    active = Column(Boolean, default=True, nullable=False)
