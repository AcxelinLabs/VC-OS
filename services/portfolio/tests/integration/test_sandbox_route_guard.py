"""F01-T12 / TC-SEC-03 (F01-NR-11): portfolio is VC-firm only.

Every route returns the same 403 {"detail": "Forbidden"} to a startup-sandbox user, with
random ids (so the answer cannot depend on whether a resource exists) and without ever
requesting a database session. A VC-firm user is not stopped by the guard.
"""

import pytest

from shared.testing_sandbox_guard import SANDBOX_USER, VC_USER, call_all_routes


def _app():
    from app.main import create_app

    return create_app()


@pytest.mark.asyncio
async def test_every_route_denies_startup_sandbox_without_touching_the_database():
    app = _app()
    results, db_requests = await call_all_routes(app, SANDBOX_USER)
    assert len(results) >= 7
    assert [(m, p, s, b) for m, p, s, b in results if (s, b) != (403, {"detail": "Forbidden"})] == []
    assert db_requests == 0


@pytest.mark.asyncio
async def test_vc_firm_user_is_not_stopped_by_the_guard():
    app = _app()
    results, _ = await call_all_routes(app, VC_USER)
    assert results  # the route list must not be empty (vacuous pass)
    assert [(m, p) for m, p, s, b in results if b == {"detail": "Forbidden"}] == []
