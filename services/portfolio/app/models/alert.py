from sqlalchemy import Boolean, Column, DateTime, Float, String
from sqlalchemy.dialects.postgresql import UUID

from shared.models.base import TenantAwareBase


class PortfolioAlert(TenantAwareBase):
    __tablename__ = "portfolio_alerts"

    startup_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    alert_type = Column(String(64), nullable=False)  # runway_critical, exec_departure, negative_signal, missed_target, competitor_raise, burn_exceeded
    severity = Column(String(16), nullable=False)  # low, medium, high, critical
    title = Column(String(256), nullable=False)
    description = Column(String(2048), nullable=False)
    metric_name = Column(String(128), nullable=True)
    threshold_value = Column(Float, nullable=True)
    actual_value = Column(Float, nullable=True)
    acknowledged = Column(Boolean, default=False, nullable=False)
    acknowledged_by = Column(String(255), nullable=True)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
