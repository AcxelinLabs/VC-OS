
from sqlalchemy import Column, DateTime, Index, String, Text
from sqlalchemy.dialects.postgresql import JSON, UUID

from shared.models.base import TenantAwareBase


class Workflow(TenantAwareBase):
    __tablename__ = "workflows"

    workflow_type = Column(
        String(50),
        nullable=False,
        comment="startup_intake | full_diligence | portfolio_health | market_scan",
    )
    status = Column(
        String(20),
        nullable=False,
        default="pending",
        comment="pending | running | paused | completed | failed | cancelled",
    )
    startup_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    triggered_by = Column(String(255), nullable=False, comment="user_id who triggered")
    config_json = Column(JSON, nullable=False, default=dict)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    error = Column(Text, nullable=True)

    __table_args__ = (
        Index("ix_workflows_tenant_status", "tenant_id", "status"),
    )
