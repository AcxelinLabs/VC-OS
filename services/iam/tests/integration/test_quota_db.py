"""F06 founder quota on REAL Postgres as ``svc_iam`` under RLS (specs F06-NR-02/03/07/08).

* 10 parallel reservations with 2 units left → exactly 2 succeed (advisory lock + one decision);
* exhausted → 402 with the counts, before any work;
* release returns the unit; commit keeps it; both idempotent;
* rolling 30-day window: a review 30 days + 1 minute old no longer counts; expired pending units neither;
* the plan comes from the server-side row only; an unset/unknown/expired plan means Free;
* another workspace's reservation is 404; VC firms are refused.
"""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import pytest_asyncio
from fastapi import Request
from sqlalchemy import text

from shared.auth.middleware import CurrentUser, get_current_user
from shared.billing.plans import plans
from shared.testing_live import require_live
from shared.testing_tenancy import bind_app, provisioned_admin, service_engine

FREE_LIMIT = plans().limit_for("free", "improvement_memo")


@pytest_asyncio.fixture
async def world():
    require_live("VCOS_TEST_DATABASE_URL")
    admin = await provisioned_admin()
    engine = service_engine("iam")
    a, b = f"startup-sandbox:{uuid.uuid4().hex}", f"startup-sandbox:{uuid.uuid4().hex}"
    try:
        yield dict(admin=admin, engine=engine, a=a, b=b)
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            for table in ("quota_reservations", "tenant_plans"):
                await conn.execute(text(f"DELETE FROM {table} WHERE tenant_id IN (:a, :b)"), {"a": a, "b": b})
        await admin.dispose()


def _client(world, tenant: str):
    from app.main import create_app

    app = create_app()
    bind_app(app, world["engine"])

    async def _user(request: Request) -> CurrentUser:
        return CurrentUser(sub="founder-1", tenant_id=tenant, email="f@example.com", roles=["admin"], name="f")

    app.dependency_overrides[get_current_user] = _user
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", headers={"x-test-tenant": tenant})


async def _seed(world, tenant, status, age, expires_in=timedelta(minutes=15)):
    now = datetime.now(tz=timezone.utc)
    async with world["admin"].begin() as conn:
        await conn.execute(text("INSERT INTO quota_reservations (id, tenant_id, action, status, user_id, expires_at, created_at) "
                                "VALUES (gen_random_uuid(), :t, 'improvement_memo', :s, 'seed', :e, :c)"),
                           {"t": tenant, "s": status, "e": now - age + expires_in, "c": now - age})


@pytest.mark.asyncio
async def test_parallel_requests_never_take_more_than_is_left(world):
    for _ in range(FREE_LIMIT - 2):
        await _seed(world, world["a"], "committed", timedelta(days=1))
    async with _client(world, world["a"]) as c:
        results = await asyncio.gather(*[c.post("/v1/quota/reserve", json={"action": "improvement_memo"}) for _ in range(10)])
    codes = sorted(r.status_code for r in results)
    assert codes == [201] * 2 + [402] * 8, codes
    refused = next(r for r in results if r.status_code == 402).json()["detail"]
    assert f"used {FREE_LIMIT} of {FREE_LIMIT}" in refused and "Upgrade your plan" in refused


@pytest.mark.asyncio
async def test_release_returns_the_unit_and_commit_keeps_it(world):
    async with _client(world, world["a"]) as c:
        r = await c.post("/v1/quota/reserve", json={"action": "improvement_memo"})
        assert r.status_code == 201 and r.json()["quota"]["used"] == 1
        rid = r.json()["reservation_id"]
        assert (await c.post(f"/v1/quota/{rid}/release")).json()["status"] == "released"
        assert (await c.post(f"/v1/quota/{rid}/release")).status_code == 200          # idempotent
        assert (await c.post(f"/v1/quota/{rid}/commit")).status_code == 409          # released stays released
        assert (await c.get("/v1/quota")).json()["used"] == 0
        r2 = await c.post("/v1/quota/reserve", json={"action": "improvement_memo"})
        rid2 = r2.json()["reservation_id"]
        assert (await c.post(f"/v1/quota/{rid2}/commit")).json()["status"] == "committed"
        q = (await c.get("/v1/quota")).json()
        assert (q["used"], q["limit"], q["remaining"], q["plan"]) == (1, FREE_LIMIT, FREE_LIMIT - 1, "free")


@pytest.mark.asyncio
async def test_the_window_is_rolling_30_days_and_expired_pending_units_do_not_count(world):
    await _seed(world, world["a"], "committed", timedelta(days=30, minutes=1))           # just out of the window
    await _seed(world, world["a"], "committed", timedelta(days=29, hours=23))            # still in it
    await _seed(world, world["a"], "pending", timedelta(hours=1), expires_in=timedelta(minutes=15))   # expired
    async with _client(world, world["a"]) as c:
        q = (await c.get("/v1/quota")).json()
    assert q["used"] == 1 and q["window_days"] == 30
    resets = datetime.fromisoformat(q["resets_at"])
    assert timedelta(minutes=50) < resets - datetime.now(tz=timezone.utc) < timedelta(hours=1, minutes=10)


@pytest.mark.asyncio
@pytest.mark.parametrize("row", [
    {"plan": "pro", "status": "active", "valid_until": None},          # limit not set by the owner → Free limit
    {"plan": "made_up", "status": "active", "valid_until": None},      # unknown plan → Free
    {"plan": "launch", "status": "active", "valid_until": "past"},     # expired one-time plan → Free
    {"plan": "pro", "status": "canceled", "valid_until": None},        # canceled → Free
])
async def test_only_a_valid_server_side_plan_changes_the_limit(world, row):
    until = datetime.now(tz=timezone.utc) - timedelta(days=1) if row["valid_until"] == "past" else None
    async with world["admin"].begin() as conn:
        await conn.execute(text("INSERT INTO tenant_plans (id, tenant_id, plan, status, valid_until, updated_by) "
                                "VALUES (gen_random_uuid(), :t, :p, :s, :u, 'test')"),
                           {"t": world["a"], "p": row["plan"], "s": row["status"], "u": until})
    async with _client(world, world["a"]) as c:
        q = (await c.get("/v1/quota", params={"plan": "launch", "limit": 999})).json()   # client params ignored
    assert q["limit"] == FREE_LIMIT
    assert q["plan"] in ("free", "pro")        # an active pro row is reported, but its unset limit is the Free limit


@pytest.mark.asyncio
async def test_another_workspaces_reservation_is_not_found_and_vc_firms_are_refused(world):
    async with _client(world, world["a"]) as c:
        rid = (await c.post("/v1/quota/reserve", json={"action": "improvement_memo"})).json()["reservation_id"]
    async with _client(world, world["b"]) as c:
        assert (await c.post(f"/v1/quota/{rid}/commit")).status_code == 404
        assert (await c.get("/v1/quota")).json()["used"] == 0
    async with _client(world, f"vc-{uuid.uuid4().hex[:8]}") as c:
        assert (await c.get("/v1/quota")).status_code == 403
        assert (await c.post("/v1/quota/reserve", json={"action": "improvement_memo"})).status_code == 403
    async with _client(world, world["a"]) as c:
        assert (await c.post("/v1/quota/reserve", json={"action": "uploads"})).status_code == 422   # not a counted action
