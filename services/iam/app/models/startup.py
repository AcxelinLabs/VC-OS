"""Startup-workspace onboarding records (specs F04-NR-07, F04-NR-12)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class ConsentRecord(TenantAwareBase):
    """A founder accepted a document version (terms, data-processing notice). Tenant = the startup
    workspace (RLS). Ingestion reads it (declared grant) to gate uploads (F04-NR-07)."""

    __tablename__ = "consent_records"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", "document", "version", name="uq_consent_record"),)

    user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    document: Mapped[str] = mapped_column(String(32), nullable=False)       # terms | data_processing
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class StartupSignupAttempt(TenantAwareBase):
    """One onboarding attempt, owned by the PLATFORM tenant (rate limits, F04-NR-12). Hashes only —
    no address, no e-mail, no user id in clear."""

    __tablename__ = "startup_signup_attempts"

    sub_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    ip_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)       # created | refused | failed
