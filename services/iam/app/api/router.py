"""IAM API router.

Endpoints:
  POST /v1/auth/token         — Validate Keycloak bearer token, return decoded user info
  GET  /v1/auth/me            — Return current user (roles, tenant, email) from JWT
  POST /v1/permissions/check  — ABAC policy check: {resource, action, context} → {allowed}
  GET  /v1/audit/logs         — Query audit logs (admin/partner only, paginated)
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.middleware import CurrentUser, deny_startup_sandbox, get_current_user, require_roles
from shared.db.session import get_tenant_db, tenant_session
from shared.utils.logging import get_logger

from app.core.audit import write_audit_log, query_audit_logs
from app.core.permissions import evaluate_abac
from app.core.token_exchange import validate_and_decode_token
from app.schemas.iam import (
    AuditLogEntry,
    AuditLogPage,
    PermissionCheckRequest,
    PermissionCheckResponse,
    TokenRequest,
    TokenResponse,
    UserInfoResponse,
)

logger = get_logger(__name__)

router = APIRouter(prefix="/v1")


# ---------------------------------------------------------------------------
# Auth endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/auth/token",
    response_model=TokenResponse,
    summary="Validate Keycloak bearer token and return decoded user info",
    tags=["auth"],
)
async def exchange_token(
    body: TokenRequest,
    request: Request,
) -> TokenResponse:
    """Accept a raw Keycloak access token, validate it against the JWKS endpoint,
    and return a structured user-info response with roles and tenant claims.

    The token arrives in the body (not the Authorization header), so the audit row is
    written in a session bound to the tenant of the *validated* token (F01-T04).
    """
    user_info = await validate_and_decode_token(body.token)

    async with tenant_session(user_info.tenant_id) as db:
        await write_audit_log(
            db=db,
            tenant_id=user_info.tenant_id,
            user_id=user_info.sub,
            action="auth.token_exchange",
            resource_type="auth",
            resource_id=None,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            metadata={"email": user_info.email},
        )

    return TokenResponse(
        sub=user_info.sub,
        tenant_id=user_info.tenant_id,
        email=user_info.email,
        name=user_info.name,
        roles=user_info.roles,
    )


@router.get(
    "/auth/me",
    response_model=UserInfoResponse,
    summary="Return current user identity from JWT",
    tags=["auth"],
)
async def get_me(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
) -> UserInfoResponse:
    """Returns the authenticated user's profile decoded from the bearer JWT."""
    return UserInfoResponse(
        sub=current_user.sub,
        tenant_id=current_user.tenant_id,
        email=current_user.email,
        name=current_user.name,
        roles=current_user.roles,
    )


# ---------------------------------------------------------------------------
# Permission check endpoint
# ---------------------------------------------------------------------------


@router.post(
    "/permissions/check",
    response_model=PermissionCheckResponse,
    summary="ABAC policy check",
    tags=["permissions"],
    dependencies=[Depends(deny_startup_sandbox)],  # F01-T12: VC-firm only
)
async def check_permission(
    body: PermissionCheckRequest,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    request: Request,
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> PermissionCheckResponse:
    """Evaluate whether the current user is allowed to perform *action* on
    *resource* given optional *context* attributes (ABAC policy)."""
    allowed, reason = evaluate_abac(
        roles=current_user.roles,
        resource=body.resource,
        action=body.action,
        context=body.context or {},
    )

    await write_audit_log(
        db=db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.sub,
        action=f"permission.check.{'allow' if allowed else 'deny'}",
        resource_type=body.resource,
        resource_id=body.resource_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        metadata={
            "action": body.action,
            "allowed": allowed,
            "reason": reason,
            "context": body.context or {},
        },
    )

    return PermissionCheckResponse(allowed=allowed, reason=reason)


# ---------------------------------------------------------------------------
# Audit log endpoint
# ---------------------------------------------------------------------------


@router.get(
    "/audit/logs",
    response_model=AuditLogPage,
    summary="Query audit logs (admin/partner only)",
    tags=["audit"],
    dependencies=[Depends(deny_startup_sandbox)],  # F01-T12: VC-firm only
)
async def get_audit_logs(
    current_user: Annotated[
        CurrentUser,
        Depends(require_roles("admin", "partner")),
    ],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    user_id: str | None = Query(default=None, description="Filter by user_id"),
    action: str | None = Query(default=None, description="Filter by action prefix"),
    resource_type: str | None = Query(default=None, description="Filter by resource_type"),
) -> AuditLogPage:
    """Return paginated audit log entries scoped to the caller's tenant.

    Partners can only see their own tenant logs.
    Admins can additionally filter across specific tenant IDs (future).
    """
    # Partners are restricted to their own tenant; admins could extend this later
    tenant_id = current_user.tenant_id

    logs, total = await query_audit_logs(
        db=db,
        tenant_id=tenant_id,
        page=page,
        page_size=page_size,
        user_id=user_id,
        action_prefix=action,
        resource_type=resource_type,
    )

    entries = [
        AuditLogEntry(
            id=str(log.id),
            tenant_id=log.tenant_id,
            user_id=log.user_id,
            action=log.action,
            resource_type=log.resource_type,
            resource_id=log.resource_id,
            ip_address=log.ip_address,
            user_agent=log.user_agent,
            metadata=log.metadata_json or {},
            created_at=log.created_at,
        )
        for log in logs
    ]

    pages = -(-total // page_size)  # ceiling division
    return AuditLogPage(
        items=entries,
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )
