
from sqlalchemy import Column, DateTime, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from shared.models.base import TenantAwareBase


class Annotation(TenantAwareBase):
    __tablename__ = "annotations"

    review_item_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    author_id = Column(String(255), nullable=False)
    content = Column(String, nullable=False)
    annotation_type = Column(
        String(32),
        nullable=False,
        default="comment",
        comment="comment, edit, suggestion",
    )
    created_at_explicit = Column(
        "annotation_created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
