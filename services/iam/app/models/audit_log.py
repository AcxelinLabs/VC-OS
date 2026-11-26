"""AuditLog SQLAlchemy model.

Extends TenantAwareBase (which provides id, tenant_id, created_at, updated_at).

Extra columns:
  user_id       — subject from the JWT ("who")
  action        — dot-separated action string, e.g. "auth.token_exchange"
  resource_type — entity class being acted on, e.g. "startup", "memo"
  resource_id   — optional UUID/string identifying the specific entity
  ip_address    — originating IP from the HTTP request
  user_agent    — User-Agent header value
  metadata_json — freeform JSONB dict for extra context
"""

from typing import Any

from sqlalchemy import Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class AuditLog(TenantAwareBase):
    """Immutable audit trail — one row per security-relevant event."""

    __tablename__ = "iam_audit_log"

    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(128), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True, default=dict
    )

    # Composite index for fast per-tenant audit queries
    __table_args__ = (
        Index("ix_iam_audit_log_tenant_created", "tenant_id", "created_at"),
        Index("ix_iam_audit_log_tenant_user", "tenant_id", "user_id"),
        Index("ix_iam_audit_log_tenant_action", "tenant_id", "action"),
    )

    def __repr__(self) -> str:
        return (
            f"<AuditLog id={self.id} tenant={self.tenant_id} "
            f"user={self.user_id} action={self.action}>"
        )
