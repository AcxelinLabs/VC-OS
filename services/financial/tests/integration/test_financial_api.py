import uuid
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
import pytest_asyncio

from shared.auth.middleware import CurrentUser


@pytest.fixture
def mock_user():
    return CurrentUser(
        sub=str(uuid.uuid4()),
        tenant_id="test-tenant",
        email="analyst@vcfund.com",
        roles=["analyst"],
        name="Test Analyst",
    )


@pytest.fixture
def mock_db():
    session = AsyncMock()
    session.execute = AsyncMock(return_value=MagicMock(scalar_one_or_none=lambda: None, scalars=lambda: MagicMock(all=lambda: [])))
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    return session


@pytest_asyncio.fixture
async def client(mock_user, mock_db):
    from app.main import create_app
    from shared.auth.middleware import get_current_user
    from shared.db.session import get_tenant_db

    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_tenant_db] = lambda: mock_db

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c


@pytest.mark.asyncio
async def test_health_returns_200(mock_user, mock_db):
    from app.main import create_app

    app = create_app()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        resp = await c.get("/health")
        assert resp.status_code == 200
        assert resp.json()["service"] == "financial"


@pytest.mark.asyncio
async def test_get_kpis_not_found(client):
    resp = await client.get(f"/v1/financial/{uuid.uuid4()}/kpis")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_anomalies_returns_list(client):
    resp = await client.get(f"/v1/financial/{uuid.uuid4()}/anomalies")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_get_runway_not_found(client):
    resp = await client.get(f"/v1/financial/{uuid.uuid4()}/runway")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_analyze_requires_body(client):
    resp = await client.post(f"/v1/financial/{uuid.uuid4()}/analyze")
    assert resp.status_code == 422  # validation error — missing body
