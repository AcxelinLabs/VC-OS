"""F01-T14: API-level check that workflow endpoints pass the caller's tenant into SQL.

Auth and DB are dependency-overridden: the caller is tenant-a, and the fake session
records every statement and returns no rows (as a foreign workflow would under the
tenant filter). This proves the router → engine → SQL wiring, not database isolation.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import get_tenant_db

from app.main import create_app


def _client(recorded: list):
    app = create_app()

    async def fake_user():
        return CurrentUser(sub="user-a", tenant_id="tenant-a", email="", roles=["analyst"])

    async def fake_db():
        session = AsyncMock()

        async def execute(stmt, *args, **kwargs):
            recorded.append(stmt)
            result = MagicMock()
            result.scalar_one_or_none.return_value = None
            result.scalars.return_value.all.return_value = []
            return result

        session.execute = execute
        yield session

    app.dependency_overrides[get_current_user] = fake_user
    app.dependency_overrides[get_tenant_db] = fake_db
    return TestClient(app)


def _tenant_params(stmt):
    compiled = stmt.compile()
    return "tenant_id" in str(compiled), list(compiled.params.values())


@pytest.mark.parametrize(
    "method, path, expected_status",
    [
        ("get", "/v1/workflows/{id}/status", 404),
        ("get", "/v1/workflows/{id}/trace", 200),
        ("post", "/v1/workflows/{id}/cancel", 400),
    ],
)
def test_endpoint_queries_are_scoped_to_caller_tenant(method, path, expected_status):
    recorded: list = []
    client = _client(recorded)
    response = getattr(client, method)(path.format(id=uuid.uuid4()))

    assert response.status_code == expected_status
    assert len(recorded) == 1
    has_tenant_column, params = _tenant_params(recorded[0])
    assert has_tenant_column
    assert "tenant-a" in params


def test_trace_of_foreign_workflow_is_empty():
    recorded: list = []
    response = _client(recorded).get(f"/v1/workflows/{uuid.uuid4()}/trace")
    assert response.status_code == 200
    assert response.json() == []
