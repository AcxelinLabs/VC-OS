
from sqlalchemy import JSON as SAJSON, Boolean, Column, Date, Float, Index, Integer, false
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import relationship

from shared.models.base import TenantAwareBase


class FinancialSnapshot(TenantAwareBase):
    __tablename__ = "financial_snapshots"

    startup_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    snapshot_date = Column(Date, nullable=False)

    # Revenue metrics
    arr = Column(Float, nullable=True)
    mrr = Column(Float, nullable=True)

    # Burn & cash
    burn_rate = Column(Float, nullable=True)
    runway_months = Column(Float, nullable=True)
    cash_on_hand = Column(Float, nullable=True)

    # Unit economics
    cac = Column(Float, nullable=True)
    ltv = Column(Float, nullable=True)
    ltv_cac_ratio = Column(Float, nullable=True)

    # Efficiency metrics
    gross_margin = Column(Float, nullable=True)
    net_revenue_retention = Column(Float, nullable=True)
    churn_rate = Column(Float, nullable=True)
    burn_multiple = Column(Float, nullable=True)

    # Team
    headcount = Column(Integer, nullable=True)

    # Raw data
    raw_kpis_json = Column(JSON, nullable=True)
    source_document_id = Column(UUID(as_uuid=True), nullable=True)
    # F02-NR-03: AI-guard review state (content-free reason codes)
    review_required = Column(Boolean, nullable=False, default=False, server_default=false())
    guard_flags_json = Column(SAJSON, nullable=False, default=list, server_default="[]")

    # Relationships
    anomalies = relationship(
        "FinancialAnomaly",
        back_populates="snapshot",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_financial_snapshots_startup_tenant", "startup_id", "tenant_id"),
    )
