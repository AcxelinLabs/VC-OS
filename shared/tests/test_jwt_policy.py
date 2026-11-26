"""F01-T07: JWT hardening — audience/azp allow-list, tenant claim rule, key rotation,
generic error bodies, and content-free denial logging."""

from __future__ import annotations

import logging
import time

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from jose import jwk, jwt

import shared.auth.middleware as mw
from shared.auth.jwt_policy import (
    TokenRejected,
    UnknownSigningKey,
    claims_to_user,
    decode_and_check,
)


def _keypair(kid: str):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    ).decode()
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()
    public_jwk = jwk.construct(public_pem, "RS256").to_dict()
    public_jwk.update({"kid": kid, "use": "sig", "alg": "RS256"})
    return private_pem, public_jwk


PRIV_1, JWK_1 = _keypair("key-1")
PRIV_2, JWK_2 = _keypair("key-2")
JWKS_1 = {"keys": [JWK_1]}
JWKS_BOTH = {"keys": [JWK_1, JWK_2]}


def _token(private_pem=PRIV_1, kid="key-1", exp_offset=3600, **claims) -> str:
    now = int(time.time())
    body = {
        "sub": "user-1",
        "tenant_id": "tenant-a",
        "email": "person@example.com",
        "azp": "vc-os-frontend",
        "iat": now,
        "exp": now + exp_offset,
        "realm_access": {"roles": ["analyst"]},
    }
    body.update(claims)
    body = {k: v for k, v in body.items() if v is not None}
    return jwt.encode(body, private_pem, algorithm="RS256", headers={"kid": kid})


# ---------------------------------------------------------------- audience (NR-05)
class TestAudience:
    def test_allowed_azp_is_accepted(self):
        assert decode_and_check(_token(), JWKS_1)["sub"] == "user-1"

    def test_allowed_aud_list_is_accepted(self):
        token = _token(azp=None, aud=["account", "vc-os-api"])
        assert decode_and_check(token, JWKS_1)["sub"] == "user-1"

    @pytest.mark.parametrize("claims", [{"azp": "other-client"}, {"azp": None, "aud": "account"}, {"azp": None}])
    def test_foreign_or_missing_audience_is_rejected(self, claims):
        with pytest.raises(TokenRejected) as err:
            decode_and_check(_token(**claims), JWKS_1)
        assert err.value.reason == "audience_not_allowed"

    def test_allow_list_is_configurable(self, monkeypatch):
        monkeypatch.setenv("JWT_ALLOWED_AUDIENCES", "only-this-client")
        with pytest.raises(TokenRejected):
            decode_and_check(_token(), JWKS_1)
        assert decode_and_check(_token(azp="only-this-client"), JWKS_1)


# ---------------------------------------------------------------- tenant rule (NR-05)
class TestTenantClaim:
    def test_tenant_id_claim_is_used(self):
        assert claims_to_user({"sub": "u", "tenant_id": "tenant-a"}).tenant_id == "tenant-a"

    def test_org_id_only_is_rejected_by_default(self, monkeypatch):
        monkeypatch.delenv("ALLOW_ORG_ID_TENANT", raising=False)
        with pytest.raises(TokenRejected) as err:
            claims_to_user({"sub": "u", "org_id": "org-x"})
        assert err.value.reason == "missing_tenant"

    def test_org_id_fallback_only_when_explicitly_enabled(self, monkeypatch):
        monkeypatch.setenv("ALLOW_ORG_ID_TENANT", "true")
        assert claims_to_user({"sub": "u", "org_id": "org-x"}).tenant_id == "org-x"

    def test_missing_sub_is_rejected(self):
        with pytest.raises(TokenRejected):
            claims_to_user({"tenant_id": "tenant-a"})


# ---------------------------------------------------------------- generic errors (NR-07)
class TestGenericErrors:
    def test_bad_signature_message_is_generic(self):
        with pytest.raises(TokenRejected) as err:
            decode_and_check(_token(private_pem=PRIV_2, kid="key-1"), JWKS_1)
        assert err.value.public_detail == "Invalid token"

    def test_expired_message(self):
        with pytest.raises(TokenRejected) as err:
            decode_and_check(_token(exp_offset=-10), JWKS_1)
        assert err.value.public_detail == "Token has expired"

    def test_unknown_kid_is_signalled(self):
        with pytest.raises(UnknownSigningKey):
            decode_and_check(_token(private_pem=PRIV_2, kid="key-2"), JWKS_1)


# ---------------------------------------------------------------- middleware end to end
@pytest.fixture
def jwks_source(monkeypatch):
    """Controls what the middleware 'downloads' from Keycloak and counts fetches."""
    state = {"jwks": JWKS_1, "fetches": 0}

    def fake_fetch():
        state["fetches"] += 1
        return state["jwks"]

    monkeypatch.setattr(mw, "_fetch_jwks", fake_fetch)
    monkeypatch.setattr(mw, "_jwks_cache", None)
    monkeypatch.setattr(mw, "_jwks_fetched_at", 0.0)
    return state


def _app() -> TestClient:
    app = FastAPI()

    @app.get("/me")
    async def me(user: mw.CurrentUser = Depends(mw.get_current_user)):
        return {"tenant": user.tenant_id}

    @app.get("/admin")
    async def admin(user: mw.CurrentUser = Depends(mw.require_roles("admin"))):
        return {"ok": True}

    return TestClient(app)


class TestMiddleware:
    def test_valid_token(self, jwks_source):
        r = _app().get("/me", headers={"Authorization": f"Bearer {_token()}"})
        assert r.status_code == 200 and r.json() == {"tenant": "tenant-a"}

    def test_401_body_is_generic(self, jwks_source):
        r = _app().get("/me", headers={"Authorization": f"Bearer {_token(azp='other')}"})
        assert r.status_code == 401
        assert r.json() == {"detail": "Invalid token"}

    def test_key_rotation_refreshes_jwks_once(self, jwks_source):
        client = _app()
        client.get("/me", headers={"Authorization": f"Bearer {_token()}"})  # caches JWKS_1
        jwks_source["jwks"] = JWKS_BOTH                                     # IdP rotates keys
        mw._jwks_fetched_at = time.monotonic() - 120                        # cache older than 60 s
        r = client.get("/me", headers={"Authorization": f"Bearer {_token(PRIV_2, 'key-2')}"})
        assert r.status_code == 200
        assert jwks_source["fetches"] == 2

    def test_refresh_is_rate_limited(self, jwks_source):
        client = _app()
        client.get("/me", headers={"Authorization": f"Bearer {_token()}"})  # fetch #1, just now
        for _ in range(5):
            r = client.get("/me", headers={"Authorization": f"Bearer {_token(PRIV_2, 'key-2')}"})
            assert r.status_code == 401
        assert jwks_source["fetches"] == 1  # no refetch within 60 s

    def test_denial_is_logged_without_pii(self, jwks_source, caplog):
        caplog.set_level(logging.WARNING, logger="vcos.auth")
        _app().get("/admin", headers={"Authorization": f"Bearer {_token()}"})
        record = next(r for r in caplog.records if r.name == "vcos.auth")
        text = record.getMessage()
        assert "reason=missing_role" in text and "route=/admin" in text
        assert "sub=user-1" in text and "tenant=tenant-a" in text
        assert "person@example.com" not in text
