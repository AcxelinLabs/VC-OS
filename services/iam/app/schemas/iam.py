"""Pydantic request / response schemas for the IAM service."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Auth schemas
# ---------------------------------------------------------------------------


class TokenRequest(BaseModel):
    """POST /v1/auth/token — body containing the raw Keycloak access token."""

    token: str = Field(
        ...,
        min_length=10,
        description="Raw Keycloak-issued JWT access token (Bearer value without 'Bearer ' prefix).",
    )


class TokenResponse(BaseModel):
    """Decoded, validated user info returned from the token exchange endpoint."""

    sub: str = Field(..., description="Subject claim — Keycloak user UUID.")
    tenant_id: str = Field(..., description="Tenant the user belongs to.")
    email: str = Field(default="", description="User email from token claims.")
    name: str = Field(default="", description="Display name from token claims.")
    roles: list[str] = Field(default_factory=list, description="Realm roles from JWT.")


class UserInfoResponse(BaseModel):
    """GET /v1/auth/me — current authenticated user's profile."""

    sub: str
    tenant_id: str
    email: str = ""
    name: str = ""
    roles: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Permission check schemas
# ---------------------------------------------------------------------------


class PermissionCheckRequest(BaseModel):
    """POST /v1/permissions/check — ABAC evaluation request."""

    resource: str = Field(
        ...,
        description="Resource type to check (e.g. 'startup', 'memo', 'portfolio').",
        examples=["startup"],
    )
    action: str = Field(
        ...,
        description="Action to evaluate (e.g. 'read', 'create', 'approve').",
        examples=["create"],
    )
    resource_id: str | None = Field(
        default=None,
        description="Optional specific resource ID (logged for audit; not used in policy eval).",
    )
    context: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Optional ABAC context attributes. Supported keys: "
            "'sensitivity' ('restricted' blocks viewer-only users)."
        ),
        examples=[{"sensitivity": "restricted"}],
    )


class PermissionCheckResponse(BaseModel):
    """Response from the permission check endpoint."""

    allowed: bool = Field(..., description="True if the action is permitted.")
    reason: str = Field(
        default="",
        description="Human-readable explanation. Empty when allowed=True.",
    )


# ---------------------------------------------------------------------------
# Audit log schemas
# ---------------------------------------------------------------------------


class AuditLogEntry(BaseModel):
    """A single audit log record returned by GET /v1/audit/logs."""

    id: str
    tenant_id: str
    user_id: str
    action: str
    resource_type: str
    resource_id: str | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditLogPage(BaseModel):
    """Paginated wrapper for audit log entries."""

    items: list[AuditLogEntry]
    total: int = Field(..., description="Total rows matching the query filters.")
    page: int = Field(..., description="Current page number (1-indexed).")
    page_size: int = Field(..., description="Number of items per page.")
    pages: int = Field(..., description="Total number of pages.")
