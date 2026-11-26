"""F06 billing on REAL Postgres (svc_iam, RLS) with the REAL Stripe library verifying signatures.

Webhook payloads are signed here with Stripe's documented scheme (``t=…,v1=HMAC-SHA256(secret, "t.payload")``)
and a local test secret — the same check Stripe deliveries go through. The checkout test calls the real
Stripe API in TEST mode and needs the owner's ``STRIPE_SECRET_KEY`` and ``STRIPE_PRICE_PRO`` (R-EV-07: it
FAILS, never skips, while they are missing).

The plan limits used here are test data (the owner has not set Pro/Launch limits yet — config/plans.yaml).
"""

import hashlib
import hmac
import json
import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import pytest_asyncio
from fastapi import Request
from sqlalchemy import text

from shared.auth.middleware import CurrentUser, get_current_user
from shared.billing.plans import Plans, load_plans
from shared.testing_live import require_live
from shared.testing_tenancy import bind_app, provisioned_admin, service_engine

SECRET = "whsec_vcos_local_test_only"
PLATFORM = "vcos-platform"


def _test_plans() -> Plans:
    data = load_plans().model_dump()
    data["plans"]["pro"]["limits"]["improvement_memo"] = 30
    data["plans"]["launch"]["limits"]["improvement_memo"] = 10
    return Plans.model_validate(data)


def _signed(event: dict, secret: str = SECRET) -> tuple[bytes, str]:
    payload = json.dumps(event).encode()
    ts = int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return payload, f"t={ts},v1={sig}"


def _event(kind: str, obj: dict) -> dict:
    return {"id": f"evt_{uuid.uuid4().hex}", "object": "event", "type": kind, "api_version": "2024-06-20",
            "created": int(time.time()), "data": {"object": obj}}


@pytest_asyncio.fixture
async def world(monkeypatch):
    require_live("VCOS_TEST_DATABASE_URL")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", SECRET)
    monkeypatch.setenv("PLATFORM_TENANT_ID", PLATFORM)
    import app.core.billing as billing
    import app.core.quota as quota

    monkeypatch.setattr(billing, "plans", _test_plans)
    monkeypatch.setattr(quota, "plans", _test_plans)
    admin = await provisioned_admin()
    engine = service_engine("iam")
    founder, vc = f"startup-sandbox:{uuid.uuid4().hex}", f"vc-{uuid.uuid4().hex[:8]}"
    async with admin.begin() as conn:                       # a real founder workspace is in the registry (F04)
        await conn.execute(text("INSERT INTO platform_tenants (id, tenant_id, subject_tenant_id, display_name, tenant_class, "
                                "plan, status, created_by) VALUES (gen_random_uuid(), :p, :t, 'Billing test', 'startup', "
                                "'free', 'active', 'test')"), {"p": PLATFORM, "t": founder})
    try:
        yield dict(admin=admin, engine=engine, founder=founder, vc=vc)
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            for t in ("tenant_plans", "iam_audit_log", "quota_reservations"):
                await conn.execute(text(f"DELETE FROM {t} WHERE tenant_id IN (:a, :b)"), {"a": founder, "b": vc})
            await conn.execute(text("DELETE FROM billing_events WHERE subject_tenant_id IN (:a, :b) OR event_id LIKE 'evt_%' "
                                    "AND created_at > now() - interval '1 hour' AND subject_tenant_id IS NULL"),
                               {"a": founder, "b": vc})
            await conn.execute(text("DELETE FROM platform_tenants WHERE subject_tenant_id = :a"), {"a": founder})
        await admin.dispose()


def _app(world, tenant: str | None = None, roles=("admin",)):
    from app.api.billing import get_session_factory
    from app.main import create_app
    from shared.db.session import make_tenant_sessionmaker

    app = create_app()
    bind_app(app, world["engine"])
    app.dependency_overrides[get_session_factory] = lambda: make_tenant_sessionmaker(world["engine"])
    if tenant:
        async def _user(request: Request) -> CurrentUser:
            return CurrentUser(sub="founder-1", tenant_id=tenant, email="founder@e2e.example", roles=list(roles), name="f")
        app.dependency_overrides[get_current_user] = _user
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t",
                             headers={"x-test-tenant": tenant} if tenant else {})


async def _deliver(world, event, secret=SECRET):
    payload, sig = _signed(event, secret)
    async with _app(world) as c:
        return await c.post("/v1/billing/webhook", content=payload, headers={"stripe-signature": sig,
                                                                             "content-type": "application/json"})


async def _plan(world, tenant):
    async with world["admin"].connect() as conn:
        return (await conn.execute(text("SELECT plan, status, valid_until, stripe_subscription_id FROM tenant_plans "
                                        "WHERE tenant_id = :t"), {"t": tenant})).one_or_none()


@pytest.mark.asyncio
async def test_a_forged_or_unsigned_event_changes_nothing(world):
    event = _event("checkout.session.completed", {"metadata": {"vcos_tenant_id": world["founder"], "vcos_plan": "pro"},
                                                  "subscription": "sub_1", "customer": "cus_1"})
    r = await _deliver(world, event, secret="whsec_someone_else")
    assert r.status_code == 400
    async with _app(world) as c:
        r2 = await c.post("/v1/billing/webhook", content=json.dumps(event).encode())       # no signature at all
    assert r2.status_code == 400
    assert await _plan(world, world["founder"]) is None


@pytest.mark.asyncio
async def test_a_paid_subscription_raises_the_limit_once_and_cancellation_returns_to_free(world):
    meta = {"vcos_tenant_id": world["founder"], "vcos_plan": "pro"}
    paid = _event("checkout.session.completed", {"metadata": meta, "subscription": "sub_42", "customer": "cus_42"})
    assert (await _deliver(world, paid)).json()["outcome"] == "processed"
    assert (await _deliver(world, paid)).json()["outcome"] == "duplicate"             # replayed: processed once
    row = await _plan(world, world["founder"])
    assert (row.plan, row.status, row.valid_until, row.stripe_subscription_id) == ("pro", "active", None, "sub_42")
    async with _app(world, world["founder"]) as c:
        q = (await c.get("/v1/billing/plans")).json()
    assert q["current"] == "pro" and q["quota"]["limit"] == 30
    # an event about an OLDER subscription never overwrites the current one
    old = _event("customer.subscription.deleted", {"id": "sub_old", "status": "canceled", "metadata": meta})
    assert (await _deliver(world, old)).json()["outcome"] == "ignored"
    assert (await _plan(world, world["founder"])).status == "active"
    gone = _event("customer.subscription.deleted", {"id": "sub_42", "status": "canceled", "metadata": meta})
    await _deliver(world, gone)
    assert (await _plan(world, world["founder"])).status == "canceled"
    async with _app(world, world["founder"]) as c:
        q = (await c.get("/v1/billing/plans")).json()
    assert q["current"] == "free" and q["quota"]["limit"] == 3
    async with world["admin"].connect() as conn:
        audits = (await conn.execute(text("SELECT count(*) FROM iam_audit_log WHERE tenant_id = :t AND action = 'plan.changed'"),
                                     {"t": world["founder"]})).scalar()
    assert audits == 2                       # paid + canceled; the replay and the older subscription changed nothing


@pytest.mark.asyncio
async def test_a_one_time_plan_is_valid_for_its_days_and_a_failed_payment_marks_past_due(world):
    meta = {"vcos_tenant_id": world["founder"], "vcos_plan": "launch"}
    await _deliver(world, _event("checkout.session.completed", {"metadata": meta, "customer": "cus_7"}))
    row = await _plan(world, world["founder"])
    assert row.plan == "launch" and row.status == "active"
    assert abs(row.valid_until - (datetime.now(tz=timezone.utc) + timedelta(days=365))) < timedelta(minutes=5)
    await _deliver(world, _event("invoice.payment_failed", {"subscription_details": {"metadata": meta}}))
    assert (await _plan(world, world["founder"])).status == "past_due"


@pytest.mark.asyncio
async def test_events_for_vc_firms_unknown_plans_or_other_types_change_nothing(world):
    for event in (_event("checkout.session.completed", {"metadata": {"vcos_tenant_id": world["vc"], "vcos_plan": "pro"}}),
                  _event("checkout.session.completed", {"metadata": {"vcos_tenant_id": world["founder"], "vcos_plan": "gold"}}),
                  _event("charge.refunded", {"metadata": {"vcos_tenant_id": world["founder"]}})):
        r = await _deliver(world, event)
        assert r.status_code == 200 and r.json()["outcome"] in ("ignored", "processed")
    assert await _plan(world, world["vc"]) is None
    row = await _plan(world, world["founder"])
    assert row is None or row.plan == "free"


@pytest.mark.asyncio
async def test_ignored_events_write_no_plan_row(world, monkeypatch):
    """Found with a REAL Stripe delivery (2026-11-26): an event for a plan that cannot be bought created a Free
    plan row for whatever workspace id it named. Ignored events now change nothing, and the recorded outcome
    says so; unknown workspaces and subscription events without an existing plan never create a row."""
    import app.core.billing as billing

    monkeypatch.setattr(billing, "plans", load_plans)                   # owner config: Pro/Launch not purchasable
    unregistered = f"startup-sandbox:{uuid.uuid4().hex}"
    for event in (_event("checkout.session.completed", {"metadata": {"vcos_tenant_id": world["founder"], "vcos_plan": "pro"}}),
                  _event("checkout.session.completed", {"metadata": {"vcos_tenant_id": unregistered, "vcos_plan": "pro"}}),
                  _event("customer.subscription.deleted", {"id": "sub_x", "status": "canceled",
                                                           "metadata": {"vcos_tenant_id": world["founder"]}})):
        r = await _deliver(world, event)
        assert r.status_code == 200 and r.json()["outcome"] == "ignored", r.text
    assert await _plan(world, world["founder"]) is None and await _plan(world, unregistered) is None
    async with world["admin"].connect() as conn:
        outcomes = (await conn.execute(text("SELECT DISTINCT outcome FROM billing_events WHERE created_at > now() - "
                                            "interval '5 minutes' AND (subject_tenant_id = :t OR subject_tenant_id IS NULL) "
                                            "AND event_type IN ('checkout.session.completed', 'customer.subscription.deleted')"),
                                       {"t": world["founder"]})).scalars().all()
    assert "processed" not in outcomes


@pytest.mark.asyncio
async def test_checkout_refusals_without_stripe_or_for_unset_plans(world, monkeypatch):
    import app.core.billing as billing

    monkeypatch.setattr(billing, "plans", load_plans)                   # the owner's config: limits not set yet
    async with _app(world, world["founder"]) as c:
        assert (await c.post("/v1/billing/checkout", json={"plan": "pro"})).status_code == 409
    monkeypatch.setattr(billing, "plans", _test_plans)
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_never_used")       # a live key is refused, never called
    async with _app(world, world["founder"]) as c:
        r = await c.post("/v1/billing/checkout", json={"plan": "pro"})
    assert r.status_code == 503 and "not set up" in r.json()["detail"]
    async with _app(world, world["vc"]) as c:
        assert (await c.post("/v1/billing/checkout", json={"plan": "pro"})).status_code == 403
    async with _app(world, world["founder"], roles=("viewer",)) as c:
        assert (await c.post("/v1/billing/checkout", json={"plan": "pro"})).status_code == 403


@pytest.mark.asyncio
async def test_real_stripe_test_checkout_session(world, monkeypatch):
    """The real Stripe API in TEST mode: a hosted Checkout URL for the Pro subscription."""
    require_live("STRIPE_SECRET_KEY", "STRIPE_PRICE_PRO")
    assert os.environ["STRIPE_SECRET_KEY"].startswith("sk_test_")
    async with _app(world, world["founder"]) as c:
        r = await c.post("/v1/billing/checkout", json={"plan": "pro"})
    assert r.status_code == 200, r.text
    assert r.json()["url"].startswith("https://checkout.stripe.com/")
