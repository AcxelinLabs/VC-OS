"""Test helper (F01-T12, TC-SEC-03): call every route of a service app as a startup-sandbox
user and as a VC-firm user. Used by each VC-firm-only service's test suite.

Kept outside ``shared/tests`` so service test suites can import it; it has no runtime use.
"""

from __future__ import annotations

import re
import uuid

import httpx
from fastapi import FastAPI

from shared.auth.jwt_policy import CurrentUser
from shared.auth.middleware import get_current_user
from shared.db.session import get_tenant_db

SANDBOX_USER = CurrentUser(sub="startup-user", tenant_id="startup-sandbox:guard-test",
                           email="s@example.com", roles=["admin", "partner", "analyst"], name="s")
VC_USER = CurrentUser(sub="vc-user", tenant_id="vc-guard-test", email="v@example.com",
                      roles=["admin", "partner", "analyst"], name="v")
_SKIP = {"/health", "/metrics", "/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}


def api_routes(app: FastAPI) -> list[tuple[str, str]]:
    """Every public route, from the OpenAPI schema (newer FastAPI versions wrap included
    routers in objects that a plain walk over ``app.routes`` does not expand)."""
    out = []
    for path, ops in app.openapi()["paths"].items():
        if path in _SKIP:
            continue
        for method in ops:
            if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                out.append((method.upper(), re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)))
    return sorted(out)


async def call_all_routes(app: FastAPI, user: CurrentUser) -> tuple[list[tuple[str, str, int, object]], int]:
    """Return [(method, path, status, body)] and how many times a DB session was requested."""
    db_requests = 0

    async def _db():
        nonlocal db_requests
        db_requests += 1
        raise AssertionError("database must not be reached")

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_tenant_db] = _db
    results = []
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                     base_url="http://t") as client:
            for method, path in api_routes(app):
                r = await client.request(method, path, json={})
                try:
                    body = r.json()
                except ValueError:
                    body = r.text
                results.append((method, path, r.status_code, body))
    finally:
        app.dependency_overrides.clear()
    return results, db_requests
