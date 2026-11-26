import uuid

from sqlalchemy import Boolean, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class RiskFlag(TenantAwareBase):
    __tablename__ = "risk_flags"

    assessment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("risk_assessments.id"),
        nullable=False,
        index=True,
    )
    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    flag_type: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # ip_assignment_missing, privacy_gap, litigation, customer_concentration, sanctions, cap_table_anomaly
    severity: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # low, medium, high, critical
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_document: Mapped[str | None] = mapped_column(String(512), nullable=True)
    remediation: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (
        Index("ix_risk_flags_startup_tenant", "startup_id", "tenant_id"),
    )
