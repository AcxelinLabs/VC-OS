"""F29-NR-07: the tenant AI policy read for the gateway — real Postgres, service roles under RLS."""

import uuid

import pytest
import pytest_asyncio
from sqlalchemy import text

from shared.db.session import make_tenant_sessionmaker, tenant_session
from shared.tenancy import ai_policy
from shared.testing_tenancy import DB_URL, provisioned_admin, service_engine

pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")


@pytest_asyncio.fixture
async def tenants():
    admin = await provisioned_admin()
    a, b = f"vc-{uuid.uuid4().hex[:8]}", f"vc-{uuid.uuid4().hex[:8]}"
    async with admin.begin() as conn:
        await conn.execute(text(
            "INSERT INTO tenant_settings (id, tenant_id, ai_policy, web_research_enabled, version, updated_by) "
            "VALUES (gen_random_uuid(), :t, 'self_hosted_only', true, 1, 'test')"), {"t": a})
    ai_policy.clear_cache()
    try:
        yield a, b
    finally:
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM tenant_settings WHERE tenant_id IN (:a, :b)"), {"a": a, "b": b})
        await admin.dispose()
        ai_policy.clear_cache()


async def _read(service, tenant):
    engine = service_engine(service)
    try:
        async with tenant_session(tenant, make_tenant_sessionmaker(engine)) as db:
            return await ai_policy.ai_policy_for(tenant, db)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_each_tenant_gets_its_own_policy(tenants):
    a, b = tenants
    assert await _read("memo", a) == "self_hosted_only"
    assert await _read("memo", b) == "default"                      # no settings row (and a's row invisible)


@pytest.mark.asyncio
async def test_unreadable_policy_fails_closed(tenants):
    a, b = tenants
    # svc_approval makes no model calls and has no grant on tenant_settings: a real permission error
    assert await _read("approval", b) == "self_hosted_only"


@pytest.mark.asyncio
async def test_policy_is_cached_per_tenant(tenants):
    a, _ = tenants
    assert await _read("memo", a) == "self_hosted_only"
    admin = await provisioned_admin()
    async with admin.begin() as conn:
        await conn.execute(text("UPDATE tenant_settings SET ai_policy = 'default' WHERE tenant_id = :t"), {"t": a})
    await admin.dispose()
    assert await _read("memo", a) == "self_hosted_only"             # within the TTL
    ai_policy.clear_cache()
    assert await _read("memo", a) == "default"


@pytest.mark.asyncio
async def test_unreadable_settings_turn_web_research_off(tenants):
    from shared.tenancy.settings import tenant_policy_for

    _, b = tenants
    engine = service_engine("approval")                              # no grant: a real permission error
    try:
        async with tenant_session(b, make_tenant_sessionmaker(engine)) as db:
            policy = await tenant_policy_for(b, db)
    finally:
        await engine.dispose()
    assert (policy.ai_policy, policy.web_research_enabled) == ("self_hosted_only", False)
