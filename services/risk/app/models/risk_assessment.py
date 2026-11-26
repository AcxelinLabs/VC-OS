import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, String, false
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class RiskAssessment(TenantAwareBase):
    __tablename__ = "risk_assessments"

    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending"
    )  # pending, in_progress, completed, failed
    overall_risk_level: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )  # low, medium, high, critical
    risk_flags_json: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list
    )
    compliance_checklist_json: Mapped[dict | None] = mapped_column(
        JSON, nullable=True
    )
    contract_analysis_json: Mapped[list | None] = mapped_column(
        JSON, nullable=True
    )
    assessed_by: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # user_id or "system"
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # F02-NR-03: AI-guard review state (content-free reason codes)
    review_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    guard_flags_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list, server_default="[]")

    __table_args__ = (
        Index("ix_risk_assessments_startup_tenant", "startup_id", "tenant_id"),
    )
