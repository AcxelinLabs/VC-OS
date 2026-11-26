"""Memo SQLAlchemy model."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, Integer, String, Text, false
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class Memo(TenantAwareBase):
    """Investment memo for a startup."""

    __tablename__ = "memos"

    startup_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    template_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(
        String(50), nullable=False, default="draft"
    )
    sections_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    composite_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    recommendation: Mapped[str | None] = mapped_column(String(50), nullable=True)
    generated_by: Mapped[str] = mapped_column(String(255), nullable=False)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # F02: AI-guard review state (content-free reason codes incl. grounding counts) and which
    # context sources were available when the memo was generated (ok | not_found | unavailable).
    review_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    guard_flags_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list, server_default="[]")
    context_status_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default="{}")
    # F07: approval lifecycle (draft -> pending_approval -> approved | back to draft). Subjects are
    # Keycloak user ids; the reason is the reviewer's comment when a memo is returned to draft.
    submitted_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    submitted_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_decision_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_decision_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # F05: "improvement" = founder feedback memo in a startup workspace; "investment" = VC memo.
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="investment", server_default="investment")

    __table_args__ = (
        CheckConstraint("status IN ('draft', 'pending_approval', 'approved')", name="ck_memos_status"),
        CheckConstraint("kind IN ('investment', 'improvement')", name="ck_memos_kind"),
        CheckConstraint("(kind = 'improvement') = (tenant_id LIKE 'startup-sandbox:%')", name="ck_memos_kind_tenant"),
    )
