"""Integration tests for the Memo API endpoints."""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import get_tenant_db


def _mock_user(
    tenant_id: str = "test-tenant",
    roles: list[str] | None = None,
) -> CurrentUser:
    """Create a mock CurrentUser for tests."""
    return CurrentUser(
        sub=str(uuid.uuid4()),
        tenant_id=tenant_id,
        email="analyst@example.com",
        roles=roles or ["analyst", "admin", "partner"],
        name="Test Analyst",
    )


@pytest.fixture
def mock_user() -> CurrentUser:
    return _mock_user()


@pytest.fixture
def mock_db() -> AsyncMock:
    db = AsyncMock()
    db.execute = AsyncMock()
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    return db


@pytest.fixture
async def authed_client(mock_user: CurrentUser, mock_db: AsyncMock):
    """Async test client with auth and DB dependencies overridden."""
    async def override_get_current_user():
        return mock_user

    async def override_get_db():
        yield mock_db

    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_tenant_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()


@pytest.fixture
async def unauthed_client():
    """Async test client with NO auth override (default auth will reject)."""
    app.dependency_overrides.clear()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


class TestHealthEndpoint:
    """Tests for the /health endpoint."""

    @pytest.mark.anyio
    async def test_health_returns_200(self) -> None:
        """The health endpoint should return 200 with service name."""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["service"] == "memo"


class TestMemoEndpoints:
    """Tests for /v1/memos endpoints."""

    @pytest.mark.anyio
    async def test_generate_memo_requires_auth(
        self, unauthed_client: AsyncClient
    ) -> None:
        """POST /v1/memos without auth should return 403."""
        response = await unauthed_client.post(
            "/v1/memos",
            json={
                "startup_id": str(uuid.uuid4()),
                "startup_name": "TestCo",
                "template_type": "full_memo",
            },
        )
        # Without valid auth, expect 403 (HTTPBearer auto_error returns 403)
        assert response.status_code in (401, 403)

    @pytest.mark.anyio
    async def test_get_memo_not_found_returns_404(
        self, authed_client: AsyncClient, mock_db: AsyncMock
    ) -> None:
        """GET /v1/memos/{id} for a non-existent memo should return 404."""
        # Mock the DB to return None (no memo found)
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_db.execute = AsyncMock(return_value=result_mock)

        memo_id = str(uuid.uuid4())
        response = await authed_client.get(f"/v1/memos/{memo_id}")
        assert response.status_code == 404

    @pytest.mark.anyio
    async def test_list_memos_returns_empty_for_new_tenant(
        self, authed_client: AsyncClient, mock_db: AsyncMock
    ) -> None:
        """GET /v1/memos should return an empty list for a tenant with no memos."""
        result_mock = MagicMock()
        result_mock.scalars.return_value = MagicMock(
            all=MagicMock(return_value=[])
        )
        mock_db.execute = AsyncMock(return_value=result_mock)

        response = await authed_client.get("/v1/memos")
        assert response.status_code == 200
        data = response.json()
        assert data == []

    @pytest.mark.anyio
    async def test_list_templates_returns_default_templates(
        self, authed_client: AsyncClient
    ) -> None:
        """GET /v1/templates should return the built-in templates."""
        response = await authed_client.get("/v1/templates")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 3
        template_types = {t["template_type"] for t in data}
        assert template_types == {"full_memo", "partner_note", "ic_brief"}
