"""F29-NR-15: a tenant that turned web research off gets no web search — through the REAL
``get_guard`` (tenant settings read as svc_risk under RLS) and the real risk API.

No paid API is called: there are no documents (no model call) and the Tavily key is cleared, so a
broken switch would surface as ``unavailable:no_key`` (503), never as a paid search.
"""

import uuid

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text

from app.main import app
from shared.auth.jwt_policy import CurrentUser
from shared.auth.middleware import get_current_user
from shared.db.session import get_tenant_db, make_tenant_sessionmaker, tenant_session
from shared.tenancy.settings import clear_cache
from shared.testing_tenancy import DB_URL, provisioned_admin, service_engine

pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")


@pytest_asyncio.fixture
async def env(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "")
    admin = await provisioned_admin()
    engine = service_engine("risk")
    off, on = f"vc-{uuid.uuid4().hex[:8]}", f"vc-{uuid.uuid4().hex[:8]}"
    async with admin.begin() as conn:
        await conn.execute(text(
            "INSERT INTO tenant_settings (id, tenant_id, ai_policy, web_research_enabled, version, updated_by) "
            "VALUES (gen_random_uuid(), :t, 'default', false, 1, 'test')"), {"t": off})
    clear_cache()
    try:
        yield dict(engine=engine, off=off, on=on)
    finally:
        app.dependency_overrides.clear()
        clear_cache()
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM tenant_settings WHERE tenant_id IN (:a, :b)"), {"a": off, "b": on})
            await conn.execute(text("DELETE FROM risk_assessments WHERE tenant_id IN (:a, :b)"), {"a": off, "b": on})
        await admin.dispose()


async def _analyze(env, tenant):
    factory = make_tenant_sessionmaker(env["engine"])

    async def _db():
        async with tenant_session(tenant, factory) as session:
            yield session

    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        sub="u1", tenant_id=tenant, email="u@x", roles=["analyst"], name="u")
    app.dependency_overrides[get_tenant_db] = _db
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        return await c.post(f"/v1/risk/{uuid.uuid4()}/analyze",
                            json={"documents_text": [], "founder_names": ["Jordan Example"]})


@pytest.mark.asyncio
async def test_web_research_off_refuses_screening_with_the_reason_and_sends_nothing(env):
    r = await _analyze(env, env["off"])
    assert r.status_code == 409, r.text
    assert "turned off in this workspace's settings" in r.json()["detail"]


@pytest.mark.asyncio
async def test_web_research_on_reaches_the_search_client(env):
    r = await _analyze(env, env["on"])                       # no settings row: default on
    assert r.status_code == 503 and "unavailable:no_key" in r.json()["detail"]   # it tried; no key in this test
