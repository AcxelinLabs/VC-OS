"""Integration tests for the Market Intelligence API."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.models.competitor import Competitor
from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import get_tenant_db

_TENANT_ID = "test-tenant-001"
_USER_SUB = "user-abc-123"
_STARTUP_ID = uuid.uuid4()


def _fake_user() -> CurrentUser:
    return CurrentUser(
        sub=_USER_SUB,
        tenant_id=_TENANT_ID,
        email="test@example.com",
        roles=["analyst"],
        name="Test User",
    )


@pytest.fixture
def mock_db() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def client(mock_db: AsyncMock):
    """Create an httpx AsyncClient with dependency overrides."""
    app.dependency_overrides[get_current_user] = lambda: _fake_user()
    app.dependency_overrides[get_tenant_db] = lambda: mock_db
    yield AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    )
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# test_health_returns_200
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_health_returns_200() -> None:
    """The /health endpoint should return 200 with correct service name."""
    # Health does not require auth or DB, so no overrides needed
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        response = await ac.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "market-intel"


# ---------------------------------------------------------------------------
# test_get_analysis_not_found_returns_404
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_analysis_not_found_returns_404(
    client: AsyncClient,
    mock_db: AsyncMock,
) -> None:
    """GET /v1/market/{startup_id} should return 404 when no analysis exists."""
    # Mock the DB execute to return no results
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_db.execute.return_value = mock_result

    async with client:
        response = await client.get(f"/v1/market/{_STARTUP_ID}")

    assert response.status_code == 404
    assert "no market analysis found" in response.json()["detail"].lower()


# ---------------------------------------------------------------------------
# test_analyze_requires_auth
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_analyze_requires_auth() -> None:
    """POST /v1/market/analyze/{startup_id} should require authentication."""
    # Clear overrides so auth is enforced
    app.dependency_overrides.clear()

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        response = await ac.post(
            f"/v1/market/analyze/{_STARTUP_ID}",
            json={
                "startup_name": "TestStartup",
                "sector": "fintech",
                "stage": "seed",
                "description": "A test startup.",
            },
        )

    # Without a bearer token, should get 403 (HTTPBearer auto_error)
    assert response.status_code in (401, 403)


# ---------------------------------------------------------------------------
# test_get_competitors_returns_list
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_competitors_returns_list(
    client: AsyncClient,
    mock_db: AsyncMock,
) -> None:
    """GET /v1/market/{startup_id}/competitors should return a list."""
    now = datetime.now(tz=timezone.utc)
    competitor_id = uuid.uuid4()

    # Create a mock competitor object with the expected attributes
    mock_competitor = MagicMock(spec=Competitor)
    mock_competitor.id = competitor_id
    mock_competitor.tenant_id = _TENANT_ID
    mock_competitor.startup_id = _STARTUP_ID
    mock_competitor.competitor_name = "Rival Corp"
    mock_competitor.competitor_domain = "rival.com"
    mock_competitor.relationship = "direct"
    mock_competitor.funding_stage = "series-a"
    mock_competitor.funding_amount_usd = 5_000_000
    mock_competitor.description = "A direct competitor"
    mock_competitor.sources_json = [{"url": "https://example.com"}]
    mock_competitor.entity_id = None
    mock_competitor.created_at = now
    mock_competitor.updated_at = None

    mock_scalars = MagicMock()
    mock_scalars.all.return_value = [mock_competitor]
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    mock_db.execute.return_value = mock_result

    async with client:
        response = await client.get(f"/v1/market/{_STARTUP_ID}/competitors")

    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["competitor_name"] == "Rival Corp"
    assert data[0]["relationship"] == "direct"
