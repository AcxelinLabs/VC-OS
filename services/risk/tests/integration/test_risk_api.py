import uuid
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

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
    session.execute = AsyncMock(return_value=MagicMock(
        scalar_one_or_none=lambda: None,
        scalars=lambda: MagicMock(all=lambda: []),
    ))
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_health_returns_200():
    from app.main import create_app
    app = create_app()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        resp = await c.get("/health")
        assert resp.status_code == 200
        assert resp.json()["service"] == "risk"


@pytest.mark.asyncio
async def test_get_flags_returns_list(mock_user, mock_db):
    from app.main import create_app
    from shared.auth.middleware import get_current_user
    from shared.db.session import get_tenant_db

    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_tenant_db] = lambda: mock_db

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        resp = await c.get(f"/v1/risk/{uuid.uuid4()}/flags")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_get_contracts_not_found(mock_user, mock_db):
    from app.main import create_app
    from shared.auth.middleware import get_current_user
    from shared.db.session import get_tenant_db

    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_tenant_db] = lambda: mock_db

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        resp = await c.get(f"/v1/risk/{uuid.uuid4()}/contracts")
        assert resp.status_code == 404
