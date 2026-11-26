"""Single source of truth for JWT acceptance rules (specs F01-T07).

Used by both validation paths: ``shared.auth.middleware`` (every service) and
``services/iam/app/core/token_exchange.py`` (IAM token endpoint).

Rules
- Signature: RS256 against the identity provider's keys.
- Audience (F01-NR-05): the token's ``aud`` must contain, or its ``azp`` (authorized
  party — the client id Keycloak puts in access tokens) must equal, one of
  ``JWT_ALLOWED_AUDIENCES`` (comma-separated; default: the two clients defined in
  ``infrastructure/keycloak/realm-export.json``). ``aud`` alone is not required because
  Keycloak access tokens commonly carry ``aud: "account"`` unless an audience mapper
  is configured — confirm against a running Keycloak in F17 [UNVERIFIED].
- Tenant (F01-NR-05): taken from ``tenant_id`` only. The old silent ``org_id``
  fallback is used only when ``ALLOW_ORG_ID_TENANT=true``.
- Errors (F01-NR-07): public messages are fixed strings — never exception text or
  any tenant identifier. The internal ``reason`` code is for logs only.
- Tenant class (F01-T12, NR-10/11, TC-SEC-07): derived ONLY from the verified tenant id
  (``startup-sandbox:`` prefix → startup, otherwise VC firm). A ``user_type`` claim, if
  present, must agree; and the client the token was issued to must agree: tokens from a
  startup client (``JWT_STARTUP_CLIENTS``, default ``vc-os-startup``) must carry a sandbox
  tenant and sandbox tenants must come from a startup client. Editing one claim therefore
  cannot move a user across the boundary. The startup client ``vc-os-startup`` exists since
  2026-11-23 (F04-T02).
- Founder onboarding (F04-NR-11): a token WITHOUT a tenant is rejected everywhere, except by
  ``claims_to_pending_founder`` (used only by IAM onboarding), which requires the startup
  client and a verified e-mail.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from jose import ExpiredSignatureError, JWTError, jwt

ALGORITHMS = ["RS256"]
DEFAULT_ALLOWED_AUDIENCES = "vc-os-api,vc-os-frontend,vc-os-startup"   # vc-os-startup: F04 founder app
DEFAULT_STARTUP_CLIENTS = "vc-os-startup"
INVALID_TOKEN = "Invalid token"
SANDBOX_PREFIX = "startup-sandbox:"
# Tenant ids are identifiers, never free text: letters, digits and . _ : - only.
# fullmatch, not match+$: in Python "$" also matches before a trailing "\n".
_TENANT_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
_USER_TYPE_TO_CLASS = {"startup": "startup", "vc": "vc_firm", "vc_firm": "vc_firm", "investor": "vc_firm"}


class TenantClass(StrEnum):
    VC_FIRM = "vc_firm"
    STARTUP = "startup"


def is_valid_tenant_id(tenant_id: str) -> bool:
    return isinstance(tenant_id, str) and _TENANT_ID_RE.fullmatch(tenant_id) is not None


def tenant_class_of(tenant_id: str) -> TenantClass:
    return TenantClass.STARTUP if tenant_id.startswith(SANDBOX_PREFIX) else TenantClass.VC_FIRM


@dataclass
class CurrentUser:
    sub: str
    tenant_id: str
    email: str
    roles: list[str] = field(default_factory=list)
    name: str = ""

    @property
    def tenant_class(self) -> TenantClass:
        return tenant_class_of(self.tenant_id)


class TokenRejected(Exception):
    """A token failed a rule. ``reason`` is a log code; ``public_detail`` is safe to return."""

    def __init__(self, reason: str, public_detail: str = INVALID_TOKEN) -> None:
        super().__init__(reason)
        self.reason = reason
        self.public_detail = public_detail


class UnknownSigningKey(TokenRejected):
    """The token's ``kid`` is not in the key set — a JWKS refresh may help."""


def allowed_audiences() -> set[str]:
    raw = os.getenv("JWT_ALLOWED_AUDIENCES", DEFAULT_ALLOWED_AUDIENCES)
    return {a.strip() for a in raw.split(",") if a.strip()}


def allow_org_id_tenant() -> bool:
    return os.getenv("ALLOW_ORG_ID_TENANT", "false").strip().lower() == "true"


def startup_clients() -> set[str]:
    raw = os.getenv("JWT_STARTUP_CLIENTS", DEFAULT_STARTUP_CLIENTS)
    return {c.strip() for c in raw.split(",") if c.strip()}


def check_tenant_class(payload: dict[str, Any], tenant_id: str) -> None:
    """Reject tokens whose user_type claim or issuing client contradicts the tenant class."""
    derived = tenant_class_of(tenant_id)
    user_type = payload.get("user_type")
    if user_type is not None:
        claimed = _USER_TYPE_TO_CLASS.get(str(user_type).strip().lower())
        if claimed != derived:
            raise TokenRejected("tenant_class_mismatch")
    from_startup_client = payload.get("azp") in startup_clients()
    if from_startup_client != (derived == TenantClass.STARTUP):
        raise TokenRejected("tenant_class_client_mismatch")


def _check_kid(token: str, key: Any) -> None:
    if not (isinstance(key, dict) and isinstance(key.get("keys"), list)):
        return  # a single key (e.g. PEM) — nothing to match against
    try:
        kid = jwt.get_unverified_header(token).get("kid")
    except JWTError as exc:
        raise TokenRejected("malformed_header") from exc
    known = {k.get("kid") for k in key["keys"]}
    if kid is not None and kid not in known:
        raise UnknownSigningKey("unknown_kid")


def check_audience(payload: dict[str, Any]) -> None:
    allowed = allowed_audiences()
    aud = payload.get("aud")
    auds = {aud} if isinstance(aud, str) else set(aud or [])
    if not (auds & allowed or payload.get("azp") in allowed):
        raise TokenRejected("audience_not_allowed")


def decode_and_check(token: str, key: Any) -> dict[str, Any]:
    """Verify signature, expiry and audience; return the claims."""
    _check_kid(token, key)
    try:
        payload = jwt.decode(token, key, algorithms=ALGORITHMS, options={"verify_aud": False})
    except ExpiredSignatureError as exc:
        raise TokenRejected("expired", "Token has expired") from exc
    except JWTError as exc:
        raise TokenRejected("invalid_signature_or_format") from exc
    check_audience(payload)
    return payload


@dataclass
class PendingFounder:
    """A founder account that has no workspace yet (F04-NR-11). Only onboarding accepts it."""

    sub: str
    email: str
    name: str = ""


def claims_to_pending_founder(payload: dict[str, Any]) -> PendingFounder:
    """F04-NR-11: accept a workspace-less token ONLY if it was issued to the startup client and
    the e-mail address is verified. Anything else (a VC client, an existing workspace, an
    unverified address) is refused, so self-registration in the shared realm never yields access."""
    if payload.get("tenant_id") or (allow_org_id_tenant() and payload.get("org_id")):
        raise TokenRejected("already_has_workspace", "This account already belongs to a workspace")
    if payload.get("azp") not in startup_clients():
        raise TokenRejected("onboarding_wrong_client", "Forbidden")
    if payload.get("email_verified") is not True:
        raise TokenRejected("email_not_verified", "Verify your e-mail address first")
    sub = payload.get("sub") or ""
    if not sub:
        raise TokenRejected("missing_sub", "Token missing sub claim")
    return PendingFounder(sub=sub, email=payload.get("email", ""), name=payload.get("name", ""))


def claims_to_user(payload: dict[str, Any]) -> CurrentUser:
    """Map verified claims to a CurrentUser, enforcing the tenant rule."""
    tenant_id = payload.get("tenant_id") or ""
    if not tenant_id and allow_org_id_tenant():
        tenant_id = payload.get("org_id") or ""
    if not tenant_id:
        raise TokenRejected("missing_tenant", "Token missing tenant_id claim")
    if not isinstance(tenant_id, str) or not is_valid_tenant_id(tenant_id):
        raise TokenRejected("invalid_tenant_format")
    check_tenant_class(payload, tenant_id)
    sub = payload.get("sub") or ""
    if not sub:
        raise TokenRejected("missing_sub", "Token missing sub claim")
    realm_access = payload.get("realm_access") or {}
    return CurrentUser(
        sub=sub,
        tenant_id=tenant_id,
        email=payload.get("email", ""),
        name=payload.get("name", ""),
        roles=list(realm_access.get("roles", [])),
    )
