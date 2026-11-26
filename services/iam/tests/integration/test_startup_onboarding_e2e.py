"""F04 founder identity on REAL services: Keycloak (realm infrastructure/keycloak/realm-export.json),
Mailpit (real SMTP), Postgres as ``svc_iam`` under RLS, and — for workspace deletion — the real
erasure stores. Keycloak's own registration and login forms are submitted over HTTP
(shared/testing_keycloak.py); the verification link is taken from the e-mail Keycloak sent.

Owner decisions 2026-11-23: same realm, separate client ``vc-os-startup``; e-mail verification;
an account has no workspace until onboarding (F04-NR-11).

Needs VCOS_LIVE_TESTS=1, VCOS_TEST_KEYCLOAK, VCOS_TEST_DATABASE_URL, VCOS_TEST_MAILPIT_URL
(tools/ci/agent_e2e_stack.ps1 + tools/ci/test_stores.ps1); the deletion test also needs the
erasure test stores (Qdrant, Neo4j, Redis, S3, VCOS_TEST_NEO4J_PASSWORD).
"""

import json
import os
import uuid
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text

import shared.auth.middleware as auth_middleware
from app.api.console import get_keycloak_admin, get_publisher, get_session_factory
from app.core.erasure_wiring import get_eraser
from app.core.keycloak_admin import KeycloakAdmin
from app.main import create_app
from shared.db.session import make_tenant_sessionmaker
from shared.tenancy.consent import DATA_NOTICE_VERSION, TERMS_VERSION
from shared.testing_keycloak import BrowserFlow, decode_claims, mailpit_link, mailpit_messages
from shared.testing_live import require_live
from shared.testing_tenancy import eraser_engine, provisioned_admin, service_engine

REALM_FILE = Path(__file__).resolve().parents[4] / "infrastructure" / "keycloak" / "realm-export.json"
PLATFORM = "vcos-platform"
STARTUP_REDIRECT = "http://localhost:3001/startup/callback"
VC_REDIRECT = "http://localhost:3001/callback"
CONSENT = {"accept_terms_version": TERMS_VERSION, "accept_data_notice_version": DATA_NOTICE_VERSION}


def _secret(client_id: str) -> str:
    realm = json.loads(REALM_FILE.read_text(encoding="utf-8"))
    return next(c for c in realm["clients"] if c["clientId"] == client_id)["secret"]


@pytest_asyncio.fixture
async def world(monkeypatch):
    require_live("VCOS_TEST_KEYCLOAK", "VCOS_TEST_DATABASE_URL", "VCOS_TEST_MAILPIT_URL")
    kc_url = os.environ["VCOS_TEST_KEYCLOAK"]
    monkeypatch.setenv("PLATFORM_TENANT_ID", PLATFORM)
    monkeypatch.setenv("SMTP_HOST", os.environ.get("VCOS_TEST_SMTP_HOST", "host.docker.internal"))
    monkeypatch.setenv("SMTP_PORT", os.environ.get("VCOS_TEST_SMTP_PORT", "52025"))
    monkeypatch.setattr(auth_middleware, "KEYCLOAK_URL", kc_url)       # verify tokens against the real realm keys
    monkeypatch.setattr(auth_middleware, "_jwks_cache", None)
    admin = await provisioned_admin()
    engine = service_engine("iam")
    kc = KeycloakAdmin(base_url=kc_url, realm="vc-os", client_secret=_secret("vcos-iam-admin"))
    published = []
    app = create_app()
    factory = make_tenant_sessionmaker(engine)
    app.dependency_overrides[get_keycloak_admin] = lambda: kc
    app.dependency_overrides[get_session_factory] = lambda: factory
    app.dependency_overrides[get_publisher] = lambda: (lambda topic, event, key=None: published.append((str(topic), event)))
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
    emails: list[str] = []
    ctx = dict(kc_url=kc_url, kc=kc, admin=admin, app=app, client=client, emails=emails, published=published,
               mailpit=os.environ["VCOS_TEST_MAILPIT_URL"])
    try:
        yield ctx
    finally:
        await client.aclose()
        tenants = []
        for email in emails:
            found = (await kc._req("find", "GET", "/users", params={"email": email, "exact": "true"})).json()
            for raw in found:
                tenants += (raw.get("attributes") or {}).get("tenant_id", [])
                await kc.delete_user(raw["id"])
        async with admin.begin() as conn:
            for table in ("consent_records", "tenant_settings", "iam_audit_log"):
                await conn.execute(text(f'DELETE FROM "{table}" WHERE tenant_id = ANY(:t)'), {"t": tenants})
            await conn.execute(text("DELETE FROM platform_tenants WHERE subject_tenant_id = ANY(:t)"), {"t": tenants})
            await conn.execute(text("DELETE FROM startup_signup_attempts WHERE tenant_id = :p"), {"p": PLATFORM})
            await conn.execute(text("DELETE FROM iam_audit_log WHERE tenant_id = :p AND action LIKE 'startup.%'"),
                               {"p": PLATFORM})
        await kc.close()
        await engine.dispose()
        await admin.dispose()


def _founder(ctx, *, extra: dict | None = None) -> tuple[str, str, BrowserFlow]:
    """Register through Keycloak's own form (startup client) and verify via the e-mailed link."""
    email = f"founder-{uuid.uuid4().hex[:10]}@e2e.example"
    password = f"Pw-{uuid.uuid4().hex[:12]}!"
    ctx["emails"].append(email)
    flow = BrowserFlow(ctx["kc_url"], "vc-os", "vc-os-startup", STARTUP_REDIRECT)
    flow.register(email, password, extra=extra)
    assert flow.code is None and "verify" in flow.page.lower(), "registration must stop at e-mail verification"
    flow.open_url(mailpit_link(ctx["mailpit"], email))
    if flow.code is None:                           # some versions show a confirmation page first
        flow.login(email, password)
    return email, password, flow


async def _post(ctx, path, token, body=None):
    return await ctx["client"].post(path, json=body or {}, headers={"Authorization": f"Bearer {token}"})


def test_sign_up_is_offered_only_on_the_founder_client():
    """Login theme infrastructure/keycloak/themes/vcos (gap found 2026-11-23): registration is on for
    the whole realm (founders), but VC-firm and platform accounts are created by administrators, so the
    VC sign-in page must not offer it, and its registration URL shows a notice instead of the form."""
    require_live("VCOS_TEST_KEYCLOAK")
    kc_url = os.environ["VCOS_TEST_KEYCLOAK"]
    vc = BrowserFlow(kc_url, "vc-os", "vc-os-frontend", VC_REDIRECT)
    founder = BrowserFlow(kc_url, "vc-os", "vc-os-startup", STARTUP_REDIRECT)
    try:
        assert 'id="kc-form-login"' in vc.open_login().page                     # the page rendered
        assert 'id="kc-registration"' not in vc.page
        closed = vc.open_registration().page
        assert 'id="vcos-registration-closed"' in closed and 'id="kc-register-form"' not in closed
        assert 'id="kc-registration"' in founder.open_login().page
        assert 'id="kc-register-form"' in founder.open_registration().page
    finally:
        vc.close()
        founder.close()


@pytest.mark.asyncio
async def test_self_registered_founder_gets_a_workspace_only_through_onboarding(world):
    ctx = world
    email, password, flow = _founder(ctx, extra={"user.attributes.tenant_id": "fund-demo", "tenant_id": "fund-demo"})
    tokens = flow.tokens()
    claims = decode_claims(tokens["access_token"])
    assert claims["azp"] == "vc-os-startup" and claims.get("email_verified") is True
    assert "tenant_id" not in claims                     # the registration form cannot set a tenant (admin-only)

    # no workspace → every ordinary route refuses the token
    r = await ctx["client"].get("/v1/notifications", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert r.status_code == 401

    # the same account through the VC client cannot onboard
    vc_flow = BrowserFlow(ctx["kc_url"], "vc-os", "vc-os-frontend", VC_REDIRECT)
    vc_tokens = vc_flow.login(email, password).tokens()
    assert (await _post(ctx, "/v1/startup/onboard", vc_tokens["access_token"], CONSENT)).status_code == 403

    # outdated terms → 409; current → a NEW startup workspace with the founder as admin
    stale = await _post(ctx, "/v1/startup/onboard", tokens["access_token"],
                        {"accept_terms_version": "2000-01-01", "accept_data_notice_version": DATA_NOTICE_VERSION})
    assert stale.status_code == 409
    r = await _post(ctx, "/v1/startup/onboard", tokens["access_token"], {**CONSENT, "company_name": "Helios Grid"})
    assert r.status_code == 201, r.text
    ws = r.json()
    assert ws["tenant_id"].startswith("startup-sandbox:") and ws["role"] == "admin" and ws["consent_current"]
    assert ws["display_name"] == "Helios Grid"
    found = (await ctx["kc"]._req("find", "GET", "/users", params={"email": email, "exact": "true"})).json()[0]
    user = await ctx["kc"].get_user(found["id"])
    assert user.tenant_id == ws["tenant_id"] and "admin" in user.roles
    assert [t for t, _ in ctx["published"]] == ["vc.tenant.settings_changed"]

    # refreshed token carries the workspace; the workspace page works; consent is recorded
    refreshed = flow.refresh(tokens["refresh_token"])
    assert decode_claims(refreshed["access_token"])["tenant_id"] == ws["tenant_id"]
    r = await ctx["client"].get("/v1/startup/workspace", headers={"Authorization": f"Bearer {refreshed['access_token']}"})
    assert r.status_code == 200 and r.json()["consent_current"] is True
    async with ctx["admin"].connect() as conn:
        docs = set((await conn.execute(text("SELECT document FROM consent_records WHERE tenant_id = :t"),
                                       {"t": ws["tenant_id"]})).scalars())
    assert docs == {"terms", "data_processing"}

    # onboarding again: with the old (workspace-less) token → 409 from Keycloak's state; with the new one → 409
    assert (await _post(ctx, "/v1/startup/onboard", tokens["access_token"], CONSENT)).status_code == 409
    assert (await _post(ctx, "/v1/startup/onboard", refreshed["access_token"], CONSENT)).status_code == 409


@pytest.mark.asyncio
async def test_onboarding_is_rate_limited_per_account(world):
    ctx = world
    _, _, flow = _founder(ctx)
    token = flow.tokens()["access_token"]
    bad = {"accept_terms_version": "old", "accept_data_notice_version": "old"}
    codes = [(await _post(ctx, "/v1/startup/onboard", token, bad)).status_code for _ in range(5)]
    assert codes == [409] * 5
    r = await _post(ctx, "/v1/startup/onboard", token, CONSENT)
    assert r.status_code == 429                                   # the 6th attempt within the hour


@pytest.mark.asyncio
async def test_founder_admin_deletes_the_workspace_and_gets_a_confirmation(world, monkeypatch):
    require_live("VCOS_TEST_QDRANT", "VCOS_TEST_NEO4J", "VCOS_TEST_REDIS", "VCOS_TEST_S3_ENDPOINT")
    import boto3
    import redis.asyncio as aioredis
    from neo4j import AsyncGraphDatabase
    from qdrant_client import AsyncQdrantClient

    from app.core.erasure import TenantEraser

    ctx = world
    email, _, flow = _founder(ctx)
    tokens = flow.tokens()
    ws = (await _post(ctx, "/v1/startup/onboard", tokens["access_token"], CONSENT)).json()
    token = flow.refresh(tokens["refresh_token"])["access_token"]

    qhost, qport = os.environ["VCOS_TEST_QDRANT"].rsplit(":", 1)
    collection = f"vc_documents_erase_{uuid.uuid4().hex[:8]}"
    qdrant = AsyncQdrantClient(host=qhost, port=int(qport))
    from qdrant_client.models import Distance, VectorParams

    await qdrant.create_collection(collection, vectors_config=VectorParams(size=4, distance=Distance.COSINE))
    neo4j = AsyncGraphDatabase.driver(os.environ["VCOS_TEST_NEO4J"],
                                      auth=("neo4j", os.environ.get("VCOS_TEST_NEO4J_PASSWORD", "")))
    redis = aioredis.from_url(os.environ["VCOS_TEST_REDIS"])
    s3 = boto3.client("s3", endpoint_url=os.environ["VCOS_TEST_S3_ENDPOINT"], region_name="us-east-1",
                      aws_access_key_id=os.environ.get("VCOS_TEST_S3_KEY", "vcostest"),
                      aws_secret_access_key=os.environ.get("VCOS_TEST_S3_SECRET", "vcostest"))
    bucket = "vcos-startup-delete-test"
    try:
        s3.create_bucket(Bucket=bucket)
    except Exception:  # noqa: BLE001 — already exists
        pass
    eraser_eng = eraser_engine()
    eraser = TenantEraser(pg_sessionmaker=make_tenant_sessionmaker(eraser_eng), qdrant_client=qdrant,
                          qdrant_collection=collection, neo4j_driver=neo4j, redis_client=redis, s3_client=s3,
                          s3_bucket=bucket, publish=MagicMock())
    ctx["app"].dependency_overrides[get_eraser] = lambda: eraser
    try:
        wrong = await _post(ctx, "/v1/startup/workspace/delete", token, {"confirm": "yes"})
        assert wrong.status_code == 422
        r = await _post(ctx, "/v1/startup/workspace/delete", token, {"confirm": "DELETE"})
        assert r.status_code == 202, r.text
        assert r.json()["users_removed"] == 1
        found = (await ctx["kc"]._req("find", "GET", "/users", params={"email": email, "exact": "true"})).json()
        assert found == []                                          # the account is gone
        async with ctx["admin"].connect() as conn:
            left = (await conn.execute(text("SELECT count(*) FROM consent_records WHERE tenant_id = :t"),
                                       {"t": ws["tenant_id"]})).scalar()
        assert left == 0
        subjects = [m.get("Subject") for m in mailpit_messages(ctx["mailpit"], email)]
        assert "Your VC-OS startup workspace was deleted" in subjects
    finally:
        await qdrant.delete_collection(collection)
        await qdrant.close()
        await neo4j.close()
        await redis.aclose()
        await eraser_eng.dispose()
