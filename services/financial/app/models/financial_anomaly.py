
from sqlalchemy import Column, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from shared.models.base import TenantAwareBase


class FinancialAnomaly(TenantAwareBase):
    __tablename__ = "financial_anomalies"

    startup_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    snapshot_id = Column(
        UUID(as_uuid=True),
        ForeignKey("financial_snapshots.id"),
        nullable=False,
        index=True,
    )

    anomaly_type = Column(
        String,
        nullable=False,
        comment="burn_spike|revenue_cliff|cac_jump|ltv_drop|churn_spike|runway_critical",
    )
    severity = Column(
        String,
        nullable=False,
        comment="low|medium|high|critical",
    )
    description = Column(Text, nullable=False)
    metric_name = Column(String, nullable=False)
    expected_value = Column(Float, nullable=True)
    actual_value = Column(Float, nullable=True)
    detected_at = Column(DateTime(timezone=True), nullable=False)

    # Relationships
    snapshot = relationship("FinancialSnapshot", back_populates="anomalies")
