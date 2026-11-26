import logging
import os
import time
from typing import Annotated

import httpx
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

# CurrentUser now lives in jwt_policy (one place for token rules); re-exported here
# because every service imports it from shared.auth.middleware.
from shared.auth.jwt_policy import (
    CurrentUser,
    PendingFounder,
    TenantClass,
    TokenRejected,
    UnknownSigningKey,
    claims_to_pending_founder,
    claims_to_user,
    decode_and_check,
    tenant_class_of,
)

__all__ = ["CurrentUser", "TenantClass", "deny_startup_sandbox", "get_current_user", "require_roles"]

_bearer = HTTPBearer(auto_error=True)
_log = logging.getLogger("vcos.auth")

KEYCLOAK_URL = os.getenv("KEYCLOAK_URL", "http://keycloak:8080")
KEYCLOAK_REALM = os.getenv("KEYCLOAK_REALM", "vc-os")
JWKS_REFRESH_MIN_INTERVAL_S = 60.0

_jwks_cache: dict | None = None
_jwks_fetched_at: float = 0.0


def _fetch_jwks() -> dict:
    url = f"{KEYCLOAK_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/certs"
    resp = httpx.get(url, timeout=10.0)
    resp.raise_for_status()
    return resp.json()


def _get_jwks(force_refresh: bool = False) -> dict:
    """Cached JWKS. A forced refresh happens at most once per JWKS_REFRESH_MIN_INTERVAL_S
    (F01-NR-06: supports key rotation without letting bad tokens hammer the IdP)."""
    global _jwks_cache, _jwks_fetched_at
    now = time.monotonic()
    stale_ok = (now - _jwks_fetched_at) >= JWKS_REFRESH_MIN_INTERVAL_S
    if _jwks_cache is None or (force_refresh and stale_ok):
        _jwks_cache = _fetch_jwks()
        _jwks_fetched_at = now
    return _jwks_cache


def _decode_token(token: str) -> dict:
    try:
        return decode_and_check(token, _get_jwks())
    except UnknownSigningKey:
        return decode_and_check(token, _get_jwks(force_refresh=True))


def _deny(request: Request | None, reason: str, code: int, detail: str,
          user: CurrentUser | None = None) -> HTTPException:
    """Log a content-free denial record (F01-NR-12) and build the response."""
    _log.warning(
        "auth_denied reason=%s status=%s route=%s sub=%s tenant=%s",
        reason, code, request.url.path if request is not None else "-",
        user.sub if user else "-", user.tenant_id if user else "-",
    )
    return HTTPException(status_code=code, detail=detail)


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(_bearer)],
) -> CurrentUser:
    try:
        payload = _decode_token(credentials.credentials)
        return claims_to_user(payload)
    except TokenRejected as rejected:
        raise _deny(request, rejected.reason, status.HTTP_401_UNAUTHORIZED,
                    rejected.public_detail) from None


async def get_pending_founder(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(_bearer)],
) -> PendingFounder:
    """F04-NR-11: ONLY for the onboarding route. A workspace-less founder token from the startup
    client with a verified e-mail; everything else 401/403 (content-free log)."""
    try:
        payload = _decode_token(credentials.credentials)
    except TokenRejected as rejected:
        raise _deny(request, rejected.reason, status.HTTP_401_UNAUTHORIZED, rejected.public_detail) from None
    try:
        return claims_to_pending_founder(payload)
    except TokenRejected as rejected:
        code = status.HTTP_409_CONFLICT if rejected.reason == "already_has_workspace" else status.HTTP_403_FORBIDDEN
        raise _deny(request, rejected.reason, code, rejected.public_detail) from None


def require_roles(*required: str):
    """FastAPI dependency factory — allows the user if they hold ANY of ``required``.

    Every call site lists alternatives (e.g. ``require_roles("admin", "partner")`` =
    "admin or partner"). Until 2026-11-15 this required ALL listed roles, which wrongly
    denied e.g. analysts on ``require_roles("analyst", "partner", "admin")`` routes.
    """
    if not required:
        raise ValueError("require_roles needs at least one role")

    async def _check(
        user: Annotated[CurrentUser, Depends(get_current_user)],
        request: Request = None,  # injected by FastAPI; optional for direct calls
    ) -> CurrentUser:
        if not any(r in user.roles for r in required):
            raise _deny(request, "missing_role", status.HTTP_403_FORBIDDEN,
                        f"Requires one of roles: {list(required)}", user)
        return user

    return _check


async def deny_startup_sandbox(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    request: Request,
) -> CurrentUser:
    """Router-level guard for VC-firm-only services (F01-T12, F01-NR-11, TC-SEC-03).

    Startup-sandbox tenants get the same 403 for every route — decided from the verified
    token before any lookup, so the response never reveals whether a resource exists.
    """
    # derived from the verified tenant id (works for any user object with tenant_id)
    if tenant_class_of(user.tenant_id) == TenantClass.STARTUP:
        raise _deny(request, "sandbox_route_denied", status.HTTP_403_FORBIDDEN, "Forbidden", user)
    return user
