"""Screening tests run the app lifespan via ``TestClient``. The lifespan's database role
check (F01-T06) needs a real Postgres; these API tests use mocked sessions, so the check
is stubbed here. The check itself is tested against a real database in
``shared/tests/test_db_roles.py`` and ``services/portfolio/tests/integration/test_startup_role_check.py``.
"""

from unittest.mock import AsyncMock, patch

import pytest


@pytest.fixture(autouse=True)
def _stub_db_role_check():
    with patch("app.main.assert_unprivileged_db_role", AsyncMock(return_value="svc_screening")):
        yield
