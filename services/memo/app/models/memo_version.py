"""MemoVersion SQLAlchemy model for edit history tracking."""
from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class MemoVersion(TenantAwareBase):
    """Tracks version history of a memo."""

    __tablename__ = "memo_versions"

    memo_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("memos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    sections_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    changed_by: Mapped[str] = mapped_column(String(255), nullable=False)
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
