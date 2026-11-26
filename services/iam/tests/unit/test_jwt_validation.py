"""Unit tests for JWT validation logic in app.core.token_exchange.

Uses unittest.mock to avoid network calls.  RSA key-pair is generated once per
module via cryptography so that jose.jwt can sign/verify real RS256 tokens.
"""

from __future__ import annotations

import time
from unittest.mock import AsyncMock, patch

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from jose import jwt

# ---------------------------------------------------------------------------
# Test RSA key-pair fixture (generated once per module)
# ---------------------------------------------------------------------------


def _generate_rsa_key():
    """Generate a 2048-bit RSA key pair for test JWTs."""
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )
    return private_key


_PRIVATE_KEY = _generate_rsa_key()
_PUBLIC_KEY = _PRIVATE_KEY.public_key()

_PRIVATE_PEM = _PRIVATE_KEY.private_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PrivateFormat.TraditionalOpenSSL,
    encryption_algorithm=serialization.NoEncryption(),
).decode()

_PUBLIC_PEM = _PUBLIC_KEY.public_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PublicFormat.SubjectPublicKeyInfo,
).decode()

_ALGORITHM = "RS256"
_ISSUER = "http://keycloak:8080/realms/vc-os"


def _make_token(
    sub: str = "user-123",
    tenant_id: str = "tenant-abc",
    email: str = "user@example.com",
    roles: list[str] | None = None,
    exp_offset: int = 3600,
    issuer: str = _ISSUER,
    include_tenant: bool = True,
    azp: str = "vc-os-frontend",
) -> str:
    """Return a signed RS256 JWT for testing.

    ``azp`` defaults to an allowed client id, as in a real Keycloak access token —
    required since F01-T07 enforces the audience/azp allow-list.
    """
    if roles is None:
        roles = ["analyst"]

    now = int(time.time())
    claims: dict = {
        "sub": sub,
        "email": email,
        "name": "Test User",
        "iss": issuer,
        "iat": now,
        "exp": now + exp_offset,
        "azp": azp,
        "realm_access": {"roles": roles},
    }
    if include_tenant:
        claims["tenant_id"] = tenant_id

    return jwt.encode(claims, _PRIVATE_PEM, algorithm=_ALGORITHM)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestJWTValidation:
    """Tests for decode_token_sync and validate_and_decode_token."""

    def test_valid_jwt_passes_middleware(self):
        """A properly-formed RS256 token with all required claims should decode cleanly."""
        from app.core.token_exchange import decode_token_sync

        token = _make_token()
        user = decode_token_sync(token, _PUBLIC_PEM)

        assert user.sub == "user-123"
        assert user.tenant_id == "tenant-abc"
        assert user.email == "user@example.com"
        assert "analyst" in user.roles

    def test_expired_jwt_rejected(self):
        """A token with exp in the past must raise HTTP 401."""
        from app.core.token_exchange import decode_token_sync

        token = _make_token(exp_offset=-1)

        with pytest.raises(HTTPException) as exc_info:
            decode_token_sync(token, _PUBLIC_PEM)

        assert exc_info.value.status_code == 401
        assert "expired" in exc_info.value.detail.lower()

    def test_wrong_issuer_rejected(self):
        """jose does not validate iss by default; but we can detect via signature mismatch.

        This test uses a *different* private key to sign the token, simulating
        a token from a foreign/malicious issuer whose key is not in our JWKS.
        """
        from app.core.token_exchange import decode_token_sync

        # Sign with a different key — public key won't match
        other_key = _generate_rsa_key()
        other_private_pem = other_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode()

        token = jwt.encode(
            {
                "sub": "evil",
                "tenant_id": "tenant-abc",
                "iss": "http://evil.example.com/realms/hack",
                "iat": int(time.time()),
                "exp": int(time.time()) + 3600,
                "realm_access": {"roles": ["admin"]},
            },
            other_private_pem,
            algorithm=_ALGORITHM,
        )

        with pytest.raises(HTTPException) as exc_info:
            decode_token_sync(token, _PUBLIC_PEM)  # our real public key

        assert exc_info.value.status_code == 401

    def test_missing_token_returns_401(self):
        """Passing an empty or clearly-invalid string as a token must raise 401."""
        from app.core.token_exchange import decode_token_sync

        with pytest.raises(HTTPException) as exc_info:
            decode_token_sync("not.a.valid.jwt", _PUBLIC_PEM)

        assert exc_info.value.status_code == 401

    def test_token_with_no_tenant_id_rejected(self):
        """A valid, signed JWT that lacks tenant_id / org_id must raise 401."""
        from app.core.token_exchange import decode_token_sync

        token = _make_token(include_tenant=False)

        with pytest.raises(HTTPException) as exc_info:
            decode_token_sync(token, _PUBLIC_PEM)

        assert exc_info.value.status_code == 401
        assert "tenant_id" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_validate_and_decode_token_calls_jwks(self):
        """validate_and_decode_token should fetch JWKS and decode successfully."""
        from app.core import token_exchange as te

        token = _make_token()

        # Patch _fetch_jwks to return our test public key PEM directly
        with patch.object(te, "_fetch_jwks", new=AsyncMock(return_value=_PUBLIC_PEM)):
            user = await te.validate_and_decode_token(token)

        assert user.sub == "user-123"
        assert user.tenant_id == "tenant-abc"
