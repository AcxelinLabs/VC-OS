"""F01-T12 / TC-SEC-03: IAM admin routes (audit logs, permission checks) are VC-firm only;
login (`/v1/auth/token`) and `/v1/auth/me` stay available to startup users."""

from unittest.mock import patch

import httpx
import pytest

from shared.auth.middleware import get_current_user
from shared.db.session import get_tenant_db
from shared.testing_sandbox_guard import SANDBOX_USER, VC_USER


def _app():
    with patch("shared.utils.tracing.setup_tracing"):
        from app.main import create_app

        return create_app()


async def _call(user, method, path, json=None):
    app = _app()
    db_requests = []

    async def _db():
        db_requests.append(1)
        raise AssertionError("database must not be reached")

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_tenant_db] = _db
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                 base_url="http://t") as c:
        r = await c.request(method, path, json=json)
    return r, db_requests


@pytest.mark.asyncio
@pytest.mark.parametrize("method, path, body", [
    ("GET", "/v1/audit/logs", None),
    ("POST", "/v1/permissions/check", {"resource": "memo", "action": "read"}),
])
async def test_admin_routes_deny_startup_sandbox(method, path, body):
    r, db_requests = await _call(SANDBOX_USER, method, path, body)
    assert (r.status_code, r.json()) == (403, {"detail": "Forbidden"})
    assert db_requests == []


@pytest.mark.asyncio
async def test_auth_me_stays_available_to_startup_users():
    r, _ = await _call(SANDBOX_USER, "GET", "/v1/auth/me")
    assert r.status_code == 200 and r.json()["tenant_id"] == SANDBOX_USER.tenant_id


@pytest.mark.asyncio
async def test_vc_firm_user_is_not_stopped_by_the_guard():
    r, db_requests = await _call(VC_USER, "GET", "/v1/audit/logs")
    # Past the guard the handler asks for a DB session (stubbed to fail → 500).
    assert r.status_code != 403 and db_requests == [1]
