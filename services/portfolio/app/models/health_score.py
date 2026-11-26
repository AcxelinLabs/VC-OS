from sqlalchemy import Column, DateTime, Float, Index
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.sql import func

from shared.models.base import TenantAwareBase


class PortfolioHealthScore(TenantAwareBase):
    __tablename__ = "portfolio_health_scores"

    startup_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    overall_score = Column(Float, nullable=False)  # 0-100
    dimensions_json = Column(JSON, nullable=False)
    kpis_snapshot_json = Column(JSON, nullable=False)
    scored_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_health_scores_startup_tenant", "startup_id", "tenant_id"),
    )
