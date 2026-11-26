
from sqlalchemy import Column, DateTime, Integer, String
from sqlalchemy.dialects.postgresql import JSON, UUID

from shared.models.base import TenantAwareBase


class ReviewItem(TenantAwareBase):
    __tablename__ = "review_items"

    entity_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    entity_type = Column(
        String(64),
        nullable=False,
        index=True,
        comment="startup, memo, communication, risk_flag, portfolio_alert",
    )
    action_type = Column(
        String(128),
        nullable=False,
        comment="advance_to_diligence, publish_memo, send_communication, "
        "update_risk_classification, override_recommendation",
    )
    status = Column(
        String(32),
        nullable=False,
        default="pending",
        index=True,
        comment="pending, approved, rejected, revision_requested, expired",
    )
    priority = Column(Integer, nullable=False, default=3, comment="1=highest, 5=lowest")
    title = Column(String(512), nullable=False)
    description = Column(String, nullable=False, default="")
    context_json = Column(JSON, nullable=True)
    assigned_roles = Column(JSON, nullable=False, default=list, comment="JSON list of roles")
    assigned_to = Column(String(255), nullable=True)
    requested_by = Column(String(255), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)
