"""F01-T04: POST /v1/auth/token writes its audit row in a session bound to the tenant of
the *validated* token (the token is in the body, so ``get_tenant_db`` cannot be used).

Real Postgres; set VCOS_TEST_DATABASE_URL (tools/db/verify_migrations.ps1 -KeepContainer).
"""

import functools
import os
import uuid
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from shared.auth.jwt_policy import CurrentUser
from shared.db.session import make_tenant_sessionmaker, tenant_session

DB_URL = os.environ.get("VCOS_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")


@pytest_asyncio.fixture
async def engine():
    eng = create_async_engine(DB_URL)
    yield eng
    await eng.dispose()


@pytest.mark.asyncio
async def test_token_exchange_audits_under_the_tokens_tenant(engine):
    import app.api.router as router_mod
    from app.main import create_app

    sub = f"user-{uuid.uuid4()}"
    user = CurrentUser(sub=sub, tenant_id="tenant-tok", email="u@example.com", roles=["analyst"], name="U")
    seen_tenant: list[str] = []
    real_write = router_mod.write_audit_log

    async def _spy_write(db, **kwargs):
        seen_tenant.append(
            (await db.execute(text("SELECT current_setting('app.current_tenant', true)"))).scalar()
        )
        return await real_write(db=db, **kwargs)

    bound = functools.partial(tenant_session, sessionmaker=make_tenant_sessionmaker(engine))
    with patch("shared.utils.tracing.setup_tracing"):
        app = create_app()
    with (
        patch.object(router_mod, "validate_and_decode_token", AsyncMock(return_value=user)),
        patch.object(router_mod, "tenant_session", bound),
        patch.object(router_mod, "write_audit_log", _spy_write),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as ac:
            resp = await ac.post("/v1/auth/token", json={"token": "opaque-test-token"})

    assert resp.status_code == 200, resp.text
    assert resp.json()["tenant_id"] == "tenant-tok"
    assert seen_tenant == ["tenant-tok"]  # the audit insert ran with the tenant bound

    async with async_sessionmaker(engine)() as s:
        rows = (
            await s.execute(
                text("SELECT tenant_id, action FROM iam_audit_log WHERE user_id = :sub"), {"sub": sub}
            )
        ).all()
        await s.execute(text("DELETE FROM iam_audit_log WHERE user_id = :sub"), {"sub": sub})
        await s.commit()
    assert [(r.tenant_id, r.action) for r in rows] == [("tenant-tok", "auth.token_exchange")]
