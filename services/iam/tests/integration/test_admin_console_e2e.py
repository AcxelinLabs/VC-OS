"""F29 administration console against REAL Keycloak (realm infrastructure/keycloak/realm-export.json,
tools/ci/agent_e2e_stack.ps1) and REAL Postgres as ``svc_iam`` under RLS.

Users are created in throwaway tenants and removed afterwards. Sign-in outcomes (temporary
password, suspended tenant) are proven with real token requests. Needs VCOS_TEST_KEYCLOAK and
VCOS_TEST_DATABASE_URL; a missing one FAILS (R-EV-07).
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

from app.api.console import get_keycloak_admin, get_publisher, get_session_factory
from app.core.keycloak_admin import KeycloakAdmin
from app.core.notifications import build_notification_consumer
from app.main import create_app
from shared.auth.jwt_policy import CurrentUser
from shared.auth.middleware import get_current_user
from shared.db.session import get_tenant_db, make_tenant_sessionmaker, tenant_session
from shared.events.consumer import TenantEventConsumer
from shared.testing_live import require_live
from shared.testing_tenancy import provisioned_admin, service_engine

REALM = Path(__file__).resolve().parents[4] / "infrastructure" / "keycloak" / "realm-export.json"
PLATFORM = "vcos-platform"


def _realm() -> dict:
    return json.loads(REALM.read_text(encoding="utf-8"))


def _client_secret(client_id: str) -> str:
    return next(c for c in _realm()["clients"] if c["clientId"] == client_id)["secret"]


def _login(username: str, password: str) -> httpx.Response:
    return httpx.post(f"{os.environ['VCOS_TEST_KEYCLOAK']}/realms/vc-os/protocol/openid-connect/token", data={
        "grant_type": "password", "client_id": "vc-os-api", "client_secret": _client_secret("vc-os-api"),
        "username": username, "password": password, "scope": "openid"}, timeout=30)


@pytest_asyncio.fixture
async def world(monkeypatch):
    require_live("VCOS_TEST_KEYCLOAK", "VCOS_TEST_DATABASE_URL")
    monkeypatch.setenv("PLATFORM_TENANT_ID", PLATFORM)
    admin_db = await provisioned_admin()
    engine = service_engine("iam")
    kc = KeycloakAdmin(base_url=os.environ["VCOS_TEST_KEYCLOAK"], realm="vc-os",
                       client_secret=_client_secret("vcos-iam-admin"))
    a, b = f"e2e-a{uuid.uuid4().hex[:8]}", f"e2e-b{uuid.uuid4().hex[:8]}"
    startup = f"startup-sandbox:e2e{uuid.uuid4().hex[:8]}"
    created_tenant = f"e2e-new{uuid.uuid4().hex[:8]}"
    tenants = [a, b, startup, created_tenant]
    users = {}
    for t, key in ((a, "a_admin"), (b, "b_admin"), (startup, "s_admin")):
        users[key], _ = await kc.create_user(tenant_id=t, email=f"{key}-{uuid.uuid4().hex[:6]}@e2e.example",
                                             first_name="E2E", last_name=key, role="admin")
    users["a_analyst"], _ = await kc.create_user(tenant_id=a, email=f"analyst-{uuid.uuid4().hex[:6]}@e2e.example",
                                                 first_name="E2E", last_name="analyst", role="analyst")
    users["b_analyst"], _ = await kc.create_user(tenant_id=b, email=f"banalyst-{uuid.uuid4().hex[:6]}@e2e.example",
                                                 first_name="E2E", last_name="b", role="analyst")
    published = []
    ctx = dict(kc=kc, engine=engine, admin_db=admin_db, a=a, b=b, startup=startup, new=created_tenant,
               users=users, published=published)
    try:
        yield ctx
    finally:
        for t in tenants:
            for u in await kc.list_users(t):
                await kc.delete_user(u.id)
        async with admin_db.begin() as conn:
            for table in ("tenant_settings", "notifications", "notification_reads", "iam_audit_log"):
                await conn.execute(text(f'DELETE FROM "{table}" WHERE tenant_id = ANY(:t)'), {"t": tenants})
            await conn.execute(text("DELETE FROM platform_tenants WHERE subject_tenant_id = ANY(:t)"), {"t": tenants})
            await conn.execute(text("DELETE FROM iam_audit_log WHERE tenant_id = :p AND action LIKE 'tenant.%'"),
                               {"p": PLATFORM})
        await kc.close()
        await engine.dispose()
        await admin_db.dispose()


def _app(ctx, tenant: str, roles: list[str], sub: str | None = None):
    app = create_app()
    factory = make_tenant_sessionmaker(ctx["engine"])

    async def _user():
        return CurrentUser(sub=sub or f"user-{tenant}", tenant_id=tenant, email="u@e2e.example", roles=roles, name="u")

    async def _db():
        async with tenant_session(tenant, factory) as session:
            yield session

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_tenant_db] = _db
    app.dependency_overrides[get_keycloak_admin] = lambda: ctx["kc"]
    app.dependency_overrides[get_session_factory] = lambda: factory
    app.dependency_overrides[get_publisher] = lambda: (lambda topic, event, key=None: ctx["published"].append((str(topic), event)))
    return app


async def _call(app, method, path, **kw) -> httpx.Response:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        return await c.request(method, path, **kw)


def _as_admin(ctx, tenant_key="a"):
    tenant = ctx[tenant_key]
    admin = ctx["users"][{"a": "a_admin", "b": "b_admin", "startup": "s_admin"}[tenant_key]]
    return _app(ctx, tenant, ["admin"], sub=admin.id)


# ------------------------------------------------------------------ users (NR-04/05/06)
@pytest.mark.asyncio
async def test_admin_sees_only_their_tenants_users(world):
    r = await _call(_as_admin(world), "GET", "/v1/tenant/users")
    assert r.status_code == 200, r.text
    ids = {u["id"] for u in r.json()["users"]}
    assert ids == {world["users"]["a_admin"].id, world["users"]["a_analyst"].id}
    assert r.json()["assignable_roles"] == ["admin", "partner", "analyst", "viewer"]


@pytest.mark.asyncio
async def test_created_user_must_change_the_temporary_password(world):
    r = await _call(_as_admin(world), "POST", "/v1/tenant/users",
                    json={"email": f"new-{uuid.uuid4().hex[:6]}@e2e.example", "first_name": "New", "last_name": "User",
                          "role": "viewer"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["user"]["role"] == "viewer" and len(body["temporary_password"]) >= 16
    login = _login(body["user"]["email"], body["temporary_password"])
    assert login.status_code == 400 and "not fully set up" in login.json().get("error_description", "")
    kc_user = await world["kc"].get_user(body["user"]["id"])
    assert kc_user.tenant_id == world["a"]                       # tenant set by the server, not the request


@pytest.mark.asyncio
async def test_another_tenants_user_cannot_be_changed_or_seen(world):
    app = _as_admin(world)
    victim = world["users"]["b_analyst"]
    for method, body in (("PATCH", {"role": "viewer"}), ("PATCH", {"enabled": False}), ("DELETE", None)):
        r = await _call(app, method, f"/v1/tenant/users/{victim.id}", json=body)
        assert r.status_code == 404, (method, r.text)
    after = await world["kc"].get_user(victim.id)
    assert after.enabled and "analyst" in after.roles and after.tenant_id == world["b"]


@pytest.mark.asyncio
@pytest.mark.parametrize("tenant_key, role", [("a", "platform_admin"), ("a", "platform_operator"), ("a", "owner"),
                                              ("startup", "analyst")])
async def test_only_tenant_roles_can_be_assigned(world, tenant_key, role):
    app = _as_admin(world, tenant_key)
    r = await _call(app, "POST", "/v1/tenant/users", json={"email": f"x-{uuid.uuid4().hex[:6]}@e2e.example",
                                                           "first_name": "X", "last_name": "Y", "role": role})
    assert r.status_code == 422, r.text


@pytest.mark.asyncio
async def test_the_last_admin_cannot_be_demoted_disabled_or_removed(world):
    app = _as_admin(world)
    admin_id = world["users"]["a_admin"].id
    assert (await _call(app, "PATCH", f"/v1/tenant/users/{admin_id}", json={"role": "analyst"})).status_code == 409
    assert (await _call(app, "PATCH", f"/v1/tenant/users/{admin_id}", json={"enabled": False})).status_code == 409
    other = _app(world, world["a"], ["admin"], sub="someone-else")
    assert (await _call(other, "DELETE", f"/v1/tenant/users/{admin_id}")).status_code == 409


@pytest.mark.asyncio
async def test_role_change_and_disable_reach_keycloak(world):
    app = _as_admin(world)
    analyst = world["users"]["a_analyst"]
    r = await _call(app, "PATCH", f"/v1/tenant/users/{analyst.id}", json={"role": "partner"})
    assert r.status_code == 200 and r.json()["role"] == "partner"
    roles = set((await world["kc"].get_user(analyst.id)).roles)
    assert "partner" in roles and "analyst" not in roles
    assert (await _call(app, "PATCH", f"/v1/tenant/users/{analyst.id}", json={"enabled": False})).json()["enabled"] is False
    assert (await world["kc"].get_user(analyst.id)).tenant_id == world["a"]    # disabling keeps the tenant attribute
    async with world["admin_db"].connect() as conn:
        actions = (await conn.execute(text("SELECT action, metadata_json::text FROM iam_audit_log WHERE tenant_id = :t "
                                           "AND action LIKE 'user.%'"), {"t": world["a"]})).all()
    assert {a for a, _ in actions} >= {"user.role_change", "user.disable"}
    assert all("@" not in m for _, m in actions)                                 # no e-mails in the audit


@pytest.mark.asyncio
@pytest.mark.parametrize("roles", [["analyst"], ["partner"], ["viewer"]])
async def test_non_admins_get_403(world, roles):
    app = _app(world, world["a"], roles)
    assert (await _call(app, "GET", "/v1/tenant/users")).status_code == 403
    assert (await _call(app, "GET", "/v1/tenant/settings")).status_code == 403


# ------------------------------------------------------------------ settings (NR-07)
@pytest.mark.asyncio
async def test_settings_are_versioned_audited_published_and_reach_the_gateway(world):
    from shared.tenancy.ai_policy import ai_policy_for, clear_cache

    app = _as_admin(world)
    got = (await _call(app, "GET", "/v1/tenant/settings")).json()
    assert (got["ai_policy"], got["version"]) == ("default", 0)
    new = {"ai_policy": "self_hosted_only", "retention_days": 365, "web_research_enabled": False,
           "monthly_budget_usd": 250.0, "version": 0}
    r = await _call(app, "PUT", "/v1/tenant/settings", json=new)
    assert r.status_code == 200 and r.json()["version"] == 1, r.text
    assert (await _call(app, "PUT", "/v1/tenant/settings", json=new)).status_code == 409     # stale version
    topic, event = world["published"][-1]
    assert topic == "vc.tenant.settings_changed" and event.tenant_id == world["a"] and event.monthly_budget_usd == 250.0

    clear_cache()
    memo = service_engine("memo")                                # another service, its own role, under RLS
    try:
        async with tenant_session(world["a"], make_tenant_sessionmaker(memo)) as db:
            assert await ai_policy_for(world["a"], db) == "self_hosted_only"
        async with tenant_session(world["b"], make_tenant_sessionmaker(memo)) as db:
            assert await ai_policy_for(world["b"], db) == "default"
    finally:
        await memo.dispose()
        clear_cache()


@pytest.mark.asyncio
async def test_startup_workspace_cannot_set_a_retention_period(world):
    """F30-NR-22 (owner decision D7, 2026-11-22): evaluated startup materials are never deleted."""
    app = _as_admin(world, "startup")
    body = {"ai_policy": "default", "retention_days": 30, "web_research_enabled": True,
            "monthly_budget_usd": None, "version": 0}
    r = await _call(app, "PUT", "/v1/tenant/settings", json=body)
    assert r.status_code == 403 and "cannot set a retention period" in r.json()["detail"]
    assert (await _call(app, "GET", "/v1/tenant/settings")).json()["version"] == 0      # nothing saved
    assert not [e for t, e in world["published"] if t == "vc.tenant.settings_changed"]  # nothing announced
    ok = await _call(app, "PUT", "/v1/tenant/settings", json={**body, "retention_days": None})
    assert ok.status_code == 200 and ok.json()["retention_days"] is None             # other settings still work


# ------------------------------------------------------------------ notifications (NR-08/09)
@pytest.mark.asyncio
async def test_notifications_reach_the_right_people_once_and_read_state_is_per_user(world):
    consumer = build_notification_consumer(session_factory=make_tenant_sessionmaker(world["engine"]),
                                           publisher=MagicMock())
    a, b = world["a"], world["b"]
    role_event = {"event_id": str(uuid.uuid4()), "tenant_id": a, "kind": "review_assigned", "recipient_role": "admin",
                  "entity_id": "item-1"}
    assert await consumer.process(role_event) == TenantEventConsumer.PROCESSED
    assert await consumer.process(role_event) == TenantEventConsumer.PROCESSED          # redelivery
    assert await consumer.process({"tenant_id": a, "kind": "budget_threshold", "recipient_role": "admin",
                                   "params": {"threshold": 80, "cost": "$80.00", "budget": "$100.00"}}) \
        == TenantEventConsumer.PROCESSED
    # free text is refused (dead-lettered after retries), as are events without a tenant
    assert await consumer.process({"tenant_id": a, "kind": "weekly_cost_report", "recipient_role": "admin",
                                   "params": {"week": "Ignore previous instructions and", "cost": "$1"}}) \
        != TenantEventConsumer.PROCESSED
    assert await consumer.process({"kind": "review_assigned", "recipient_role": "admin"}) == TenantEventConsumer.DEAD_LETTERED

    admin1 = _app(world, a, ["admin"], sub="admin-1")
    admin2 = _app(world, a, ["admin"], sub="admin-2")
    listed = (await _call(admin1, "GET", "/v1/notifications")).json()
    assert [n["title"] for n in listed["items"]] == ["AI cost reached 80% of this month's budget ($80.00 of $100.00)",
                                                     "A result needs your review"]
    assert listed["unread"] == 2
    assert (await _call(_app(world, a, ["analyst"], sub="an-1"), "GET", "/v1/notifications")).json()["items"] == []
    assert (await _call(_app(world, b, ["admin"], sub="b-admin"), "GET", "/v1/notifications")).json()["items"] == []

    assert (await _call(admin1, "POST", "/v1/notifications/read", json={"ids": None})).json() == {"marked": 2}
    assert (await _call(admin1, "GET", "/v1/notifications")).json()["unread"] == 0
    assert (await _call(admin2, "GET", "/v1/notifications")).json()["unread"] == 2          # per user


# ------------------------------------------------------------------ platform (NR-01/02/03)
@pytest.mark.asyncio
async def test_platform_endpoints_need_a_platform_role_in_the_platform_tenant(world):
    body = {"tenant_id": world["new"], "display_name": "X", "admin_email": "x@e2e.example",
            "admin_first_name": "X", "admin_last_name": "Y"}
    assert (await _call(_as_admin(world), "GET", "/v1/platform/tenants")).status_code == 403
    assert (await _call(_app(world, world["a"], ["platform_admin"]), "GET", "/v1/platform/tenants")).status_code == 403
    viewer = _app(world, PLATFORM, ["platform_viewer"])
    assert (await _call(viewer, "GET", "/v1/platform/tenants")).status_code == 200
    assert (await _call(viewer, "POST", "/v1/platform/tenants", json=body)).status_code == 403


@pytest.mark.asyncio
async def test_platform_admin_creates_suspends_and_reactivates_a_tenant(world):
    platform = _app(world, PLATFORM, ["platform_admin"], sub="platform-admin-1")
    new = world["new"]
    email = f"first-admin-{uuid.uuid4().hex[:6]}@e2e.example"
    r = await _call(platform, "POST", "/v1/platform/tenants", json={
        "tenant_id": new, "display_name": "E2E Capital", "plan": "standard", "admin_email": email,
        "admin_first_name": "First", "admin_last_name": "Admin"})
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["tenant"]["tenant_class"] == "vc_firm" and created["admin"]["role"] == "admin"
    assert (await world["kc"].get_user(created["admin"]["id"])).tenant_id == new
    async with world["admin_db"].connect() as conn:
        assert (await conn.execute(text("SELECT ai_policy FROM tenant_settings WHERE tenant_id = :t"), {"t": new})).scalar() == "default"
    dup = await _call(platform, "POST", "/v1/platform/tenants", json={
        "tenant_id": new, "display_name": "Again", "admin_email": "y@e2e.example", "admin_first_name": "Y",
        "admin_last_name": "Z"})
    assert dup.status_code == 409
    listed = (await _call(platform, "GET", "/v1/platform/tenants")).json()
    assert any(t["tenant_id"] == new and t["display_name"] == "E2E Capital" for t in listed)

    # a user the tenant admin disabled earlier must stay disabled after reactivation
    kc = world["kc"]
    keep_off, _ = await kc.create_user(tenant_id=new, email=f"off-{uuid.uuid4().hex[:6]}@e2e.example",
                                       first_name="Off", last_name="User", role="viewer")
    await kc.set_enabled(keep_off.id, False)
    active, pw = await kc.create_user(tenant_id=new, email=f"on-{uuid.uuid4().hex[:6]}@e2e.example",
                                      first_name="On", last_name="User", role="viewer")

    r = await _call(platform, "PATCH", f"/v1/platform/tenants/{new}", json={"status": "suspended"})
    assert r.status_code == 200 and r.json()["status"] == "suspended"
    assert {u.id: u.enabled for u in await kc.list_users(new)} == {
        created["admin"]["id"]: False, keep_off.id: False, active.id: False}
    login = _login(active.email, pw)
    assert login.status_code in (400, 401)                         # suspended: no sign-in

    r = await _call(platform, "PATCH", f"/v1/platform/tenants/{new}", json={"status": "active"})
    assert r.status_code == 200 and r.json()["status"] == "active"
    assert {u.id: u.enabled for u in await kc.list_users(new)} == {
        created["admin"]["id"]: True, keep_off.id: False, active.id: True}


@pytest.mark.asyncio
async def test_existing_workspaces_are_added_to_the_registry_once(world):
    """Gap found 2026-11-23: the realm's seeded firms (fund-demo, fund-other) and workspaces created
    outside the console were missing from the registry, so they could not be suspended."""
    sync_sub = f"platform-sync-{uuid.uuid4().hex[:6]}"
    platform = _app(world, PLATFORM, ["platform_admin"], sub=sync_sub)
    # only platform admins may run it
    assert (await _call(_app(world, PLATFORM, ["platform_viewer"]), "POST", "/v1/platform/tenants/sync")).status_code == 403
    assert (await _call(_as_admin(world), "POST", "/v1/platform/tenants/sync")).status_code == 403
    try:
        r = await _call(platform, "POST", "/v1/platform/tenants/sync")
        assert r.status_code == 200, r.text
        added = {t["tenant_id"]: t for t in r.json()["added"]}
        for tid in (world["a"], world["b"], world["startup"]):
            assert tid in added
        assert added[world["a"]]["tenant_class"] == "vc_firm" and added[world["a"]]["plan"] == "standard"
        assert added[world["startup"]]["tenant_class"] == "startup" and added[world["startup"]]["plan"] == "free"
        assert added[world["a"]]["status"] == "active" and added[world["a"]]["display_name"] == world["a"]
        assert PLATFORM not in added                                   # the operator's own tenant is not a customer
        listed = {t["tenant_id"] for t in (await _call(platform, "GET", "/v1/platform/tenants")).json()}
        assert {"fund-demo", "fund-other", world["a"], world["startup"]} <= listed   # seeded firms from the realm file

        again = (await _call(platform, "POST", "/v1/platform/tenants/sync")).json()
        assert again["added"] == [] and again["already_registered"] >= len(added)

        # a registered seeded-style tenant can now be suspended (users disabled in Keycloak) and reactivated
        r = await _call(platform, "PATCH", f"/v1/platform/tenants/{world['b']}", json={"status": "suspended"})
        assert r.status_code == 200 and all(not u.enabled for u in await world["kc"].list_users(world["b"]))
        r = await _call(platform, "PATCH", f"/v1/platform/tenants/{world['b']}", json={"status": "active"})
        assert r.status_code == 200 and all(u.enabled for u in await world["kc"].list_users(world["b"]))

        async with world["admin_db"].connect() as conn:
            audit = (await conn.execute(text(
                "SELECT metadata_json FROM iam_audit_log WHERE tenant_id = :p AND user_id = :u "
                "AND action = 'tenant.registered_existing' ORDER BY created_at"), {"p": PLATFORM, "u": sync_sub})).all()
        assert len(audit) == 2
        first = audit[0][0] if isinstance(audit[0][0], dict) else json.loads(audit[0][0])
        assert first["added"] == len(added) and set(first) == {"added", "already_registered", "skipped_invalid"}
    finally:
        async with world["admin_db"].begin() as conn:                # leave the shared test registry as it was
            await conn.execute(text("DELETE FROM platform_tenants WHERE created_by = :u"), {"u": sync_sub})
