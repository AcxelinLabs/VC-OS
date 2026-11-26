"""Token exchange — validate a Keycloak-issued JWT and return a structured user object.

Flow:
1. Fetch JWKS from Keycloak (cached per process; forced refresh rate-limited).
2. Validate the token with the shared rules in ``shared.auth.jwt_policy``
   (RS256, audience/azp allow-list, expiry) — the same rules every service uses.
3. Map claims to ``CurrentUser`` (tenant from ``tenant_id`` only unless
   ``ALLOW_ORG_ID_TENANT=true``).

Error responses are fixed strings (no exception text) — specs F01-T07 / F01-NR-07.
The JWKS cache is module-level and can be cleared in tests by setting
``_jwks_cache = None``.
"""

import os
import time
from typing import Any

import httpx
from fastapi import HTTPException, status

from shared.auth.jwt_policy import (
    ALGORITHMS,  # noqa: F401  (kept for importers)
    TokenRejected,
    UnknownSigningKey,
    claims_to_user,
    decode_and_check,
)
from shared.auth.middleware import CurrentUser
from shared.utils.logging import get_logger

logger = get_logger(__name__)

KEYCLOAK_URL = os.getenv("KEYCLOAK_URL", "http://keycloak:8080")
KEYCLOAK_REALM = os.getenv("KEYCLOAK_REALM", "vc-os")
JWKS_REFRESH_MIN_INTERVAL_S = 60.0

_jwks_cache: dict | None = None
_jwks_fetched_at: float = 0.0


def _jwks_url() -> str:
    return f"{KEYCLOAK_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/certs"


async def _fetch_jwks(force_refresh: bool = False) -> dict:
    """Fetch JWKS from Keycloak, using a module-level cache; refresh at most once a minute."""
    global _jwks_cache, _jwks_fetched_at
    now = time.monotonic()
    if _jwks_cache is not None and not (
        force_refresh and (now - _jwks_fetched_at) >= JWKS_REFRESH_MIN_INTERVAL_S
    ):
        return _jwks_cache

    logger.info("fetching_jwks", force_refresh=force_refresh)
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.get(_jwks_url())
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            logger.error("jwks_fetch_failed", error_type=type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Identity provider unavailable",
            ) from exc

    _jwks_cache = resp.json()
    _jwks_fetched_at = now
    return _jwks_cache


def _extract_claims(payload: dict[str, Any]) -> CurrentUser:
    """Map raw JWT claims to a CurrentUser (shared tenant/sub rules)."""
    try:
        return claims_to_user(payload)
    except TokenRejected as rejected:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, rejected.public_detail) from None


def _to_http(rejected: TokenRejected) -> HTTPException:
    logger.warning("token_rejected", reason=rejected.reason)
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=rejected.public_detail)


async def validate_and_decode_token(token: str) -> CurrentUser:
    """Validate a Keycloak-issued JWT and return a CurrentUser.

    Raises HTTP 401 on any validation failure. Refreshes the JWKS once (rate-limited)
    only when the token's key id is unknown — i.e. on key rotation.
    """
    jwks = await _fetch_jwks()
    try:
        try:
            payload = decode_and_check(token, jwks)
        except UnknownSigningKey:
            payload = decode_and_check(token, await _fetch_jwks(force_refresh=True))
        return claims_to_user(payload)
    except TokenRejected as rejected:
        raise _to_http(rejected) from None


def decode_token_sync(token: str, jwks: Any) -> CurrentUser:
    """Synchronous variant used in unit tests — the caller supplies the key set or PEM.

    Applies exactly the same rules as ``validate_and_decode_token``.
    """
    try:
        return claims_to_user(decode_and_check(token, jwks))
    except TokenRejected as rejected:
        raise _to_http(rejected) from None
