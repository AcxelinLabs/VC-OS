"""F01-T12: tenant class, token consistency (TC-SEC-07), sandbox route guard, and the
static rule that no request can supply a tenant id (TC-SEC-02, rule R-TEN-02)."""

import ast
import logging
import pathlib
import time

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Depends, FastAPI
from jose import jwt

from shared.auth import middleware
from shared.auth.jwt_policy import (
    TenantClass,
    TokenRejected,
    claims_to_user,
    is_valid_tenant_id,
    tenant_class_of,
)
from shared.auth.middleware import deny_startup_sandbox

REPO = pathlib.Path(__file__).resolve().parents[2]
_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PRIV = _KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                           serialization.NoEncryption()).decode()
_PUB = _KEY.public_key().public_bytes(serialization.Encoding.PEM,
                                      serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def _claims(tenant="vc-fund-a", azp="vc-os-frontend", **extra):
    now = int(time.time())
    return {"sub": "u1", "tenant_id": tenant, "azp": azp, "iat": now, "exp": now + 600,
            "realm_access": {"roles": ["analyst"]}, **extra}


# ------------------------------------------------------------------ class + format
@pytest.mark.parametrize("tenant, cls", [
    ("vc-fund-a", TenantClass.VC_FIRM),
    ("startup-sandbox:123", TenantClass.STARTUP),
    ("startup-sandboxx:1", TenantClass.VC_FIRM),
])
def test_tenant_class_is_derived_from_tenant_id(tenant, cls):
    assert tenant_class_of(tenant) == cls


@pytest.mark.parametrize("tenant", ["", " startup-sandbox:1", "a b", "t%", "t\n", "x" * 129, "-lead", "t'--"])
def test_invalid_tenant_ids_are_rejected(tenant):
    assert not is_valid_tenant_id(tenant)
    with pytest.raises(TokenRejected):
        claims_to_user(_claims(tenant=tenant))


# ------------------------------------------------------------------ TC-SEC-07
@pytest.mark.parametrize("claims, reason", [
    (_claims(tenant="vc-fund-a", user_type="startup"), "tenant_class_mismatch"),      # edited tenant
    (_claims(tenant="startup-sandbox:1", azp="vc-os-startup", user_type="vc"), "tenant_class_mismatch"),
    (_claims(tenant="startup-sandbox:1", azp="vc-os-frontend"), "tenant_class_client_mismatch"),
    (_claims(tenant="vc-fund-a", azp="vc-os-startup"), "tenant_class_client_mismatch"),  # startup pool → VC tenant
    (_claims(tenant="vc-fund-a", user_type="nonsense"), "tenant_class_mismatch"),
])
def test_inconsistent_tokens_are_rejected(claims, reason):
    with pytest.raises(TokenRejected) as exc:
        claims_to_user(claims)
    assert exc.value.reason == reason


def test_consistent_tokens_are_accepted():
    assert claims_to_user(_claims()).tenant_class == TenantClass.VC_FIRM
    assert claims_to_user(_claims(user_type="vc")).tenant_class == TenantClass.VC_FIRM
    user = claims_to_user(_claims(tenant="startup-sandbox:42", azp="vc-os-startup", user_type="startup"))
    assert user.tenant_class == TenantClass.STARTUP


# ------------------------------------------------------------------ end to end with signed tokens
@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(middleware, "_get_jwks", lambda force_refresh=False: _PUB)
    monkeypatch.setenv("JWT_ALLOWED_AUDIENCES", "vc-os-api,vc-os-frontend,vc-os-startup")
    a = FastAPI()

    @a.get("/vc-only", dependencies=[Depends(deny_startup_sandbox)])
    async def vc_only():
        return {"ok": True}

    return a


async def _get(app, claims):
    token = jwt.encode(claims, _PRIV, algorithm="RS256")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        return await c.get("/vc-only", headers={"Authorization": f"Bearer {token}"})


@pytest.mark.asyncio
async def test_tc_sec_07_forged_vc_tenant_on_startup_token_is_401(app):
    r = await _get(app, _claims(tenant="vc-fund-a", azp="vc-os-startup", user_type="startup"))
    assert r.status_code == 401 and r.json() == {"detail": "Invalid token"}


@pytest.mark.asyncio
async def test_sandbox_user_gets_generic_403_and_denial_is_logged(app, caplog):
    with caplog.at_level(logging.WARNING, logger="vcos.auth"):
        r = await _get(app, _claims(tenant="startup-sandbox:7", azp="vc-os-startup", user_type="startup"))
    assert r.status_code == 403 and r.json() == {"detail": "Forbidden"}
    assert any("reason=sandbox_route_denied" in m and "tenant=startup-sandbox:7" in m for m in caplog.messages)


@pytest.mark.asyncio
async def test_vc_user_passes_the_guard(app):
    r = await _get(app, _claims())
    assert r.status_code == 200


# ------------------------------------------------------------------ TC-SEC-02 (static)
def _schema_fields() -> dict[str, set[str]]:
    fields: dict[str, set[str]] = {}
    for f in REPO.glob("services/*/app/schemas/*.py"):
        for node in ast.parse(f.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.ClassDef):
                fields[node.name] = {s.target.id for s in node.body
                                     if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name)}
    return fields


def test_no_request_parameter_or_body_can_carry_a_tenant_id():
    schemas = _schema_fields()
    offenders = []
    for f in REPO.glob("services/*/app/api/*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.AsyncFunctionDef)
                    and any("router." in ast.unparse(d) for d in node.decorator_list)):
                continue
            for arg in node.args.args + node.args.kwonlyargs:
                annotation = ast.unparse(arg.annotation) if arg.annotation else ""
                if arg.arg == "tenant_id":
                    offenders.append(f"{f.name}:{node.name} param tenant_id")
                for name, flds in schemas.items():
                    if name in annotation.replace("Annotated[", "").split("[")[0].split(",")[0].strip() \
                            and annotation.split(",")[0].strip().endswith(name) and "tenant_id" in flds:
                        offenders.append(f"{f.name}:{node.name} body {name}.tenant_id")
    assert offenders == []
