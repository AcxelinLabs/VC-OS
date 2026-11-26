
from sqlalchemy import Column, DateTime, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from shared.models.base import TenantAwareBase


class Decision(TenantAwareBase):
    __tablename__ = "decisions"

    review_item_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    entity_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    decision = Column(
        String(32),
        nullable=False,
        comment="approved, rejected, revision_requested",
    )
    decided_by = Column(String(255), nullable=False)
    comment = Column(String, nullable=True)
    override_reason = Column(String, nullable=True, comment="If overriding AI recommendation")
    decided_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
