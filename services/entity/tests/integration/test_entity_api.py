"""Integration tests for the Entity Resolution HTTP API.

All external dependencies (database, Neo4j, Kafka) are replaced with
in-memory stubs via FastAPI dependency overrides and unittest.mock.
No real network connections are made.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
import httpx
from httpx import ASGITransport

from app.main import create_app
from app.models.entity import CanonicalEntity
from shared.auth.middleware import CurrentUser
from shared.db.session import get_tenant_db


# ---------------------------------------------------------------------------
# Test doubles
# ---------------------------------------------------------------------------


def _make_current_user(
    tenant_id: str = "test-tenant",
    roles: list[str] | None = None,
) -> CurrentUser:
    return CurrentUser(
        sub="user-sub-1",
        tenant_id=tenant_id,
        email="test@example.com",
        roles=roles or ["analyst"],
    )


def _make_entity_row(
    tenant_id: str = "test-tenant",
    entity_type: str = "startup",
    canonical_name: str = "Test Corp",
) -> CanonicalEntity:
    """Build a CanonicalEntity without a real DB session."""
    entity = CanonicalEntity()  # transient, instrumented instance
    entity.id = uuid.uuid4()
    entity.tenant_id = tenant_id
    entity.entity_type = entity_type
    entity.canonical_name = canonical_name
    entity.domain = None
    entity.aliases = []
    entity.metadata_json = {}
    entity.confidence = 0.9
    entity.status = "active"
    entity.merged_into_id = None
    entity.neo4j_node_id = None
    entity.created_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    entity.updated_at = None
    entity.mentions = []
    return entity


# ---------------------------------------------------------------------------
# App fixture with all I/O mocked out
# ---------------------------------------------------------------------------


@pytest.fixture()
def app_with_mocks():
    """Return a FastAPI test app with dependencies overridden."""
    # Patch GraphBuilder and Kafka consumer so the lifespan doesn't try real
    # connections.
    with (
        patch("app.main.GraphBuilder") as MockGraphBuilder,
        patch("app.main.start_consumer"),
        patch("app.main.stop_consumer"),
        patch("app.main.setup_tracing"),
    ):
        mock_graph = AsyncMock()
        MockGraphBuilder.return_value = mock_graph

        app = create_app()

        # Store the mock so tests can configure return values.
        app.state._mock_graph = mock_graph

        yield app


@pytest_asyncio.fixture()
async def client(app_with_mocks):
    """Yield an AsyncClient bound to the test app."""
    transport = ASGITransport(app=app_with_mocks)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as ac:
        yield ac, app_with_mocks


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _override_auth(app, user: CurrentUser):
    """Install an auth override that always returns *user*."""
    from shared.auth.middleware import get_current_user

    async def _fake_auth():
        return user

    app.dependency_overrides[get_current_user] = _fake_auth


def _override_db(app, mock_session):
    """Install a DB override that always yields *mock_session*."""

    async def _fake_db():
        yield mock_session

    app.dependency_overrides[get_tenant_db] = _fake_db


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_health_endpoint_returns_200(client):
    ac, app = client
    response = await ac.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "entity"


@pytest.mark.asyncio
async def test_list_entities_empty_for_new_tenant(client):
    ac, app = client
    user = _make_current_user(tenant_id="brand-new-tenant")
    _override_auth(app, user)

    # Mock DB session — execute().scalars().all() returns empty list.
    mock_session = AsyncMock()
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = []
    mock_execute_result = MagicMock()
    mock_execute_result.scalars.return_value = mock_scalars
    mock_execute_result.scalar_one.return_value = 0  # total count = 0
    mock_session.execute = AsyncMock(return_value=mock_execute_result)
    _override_db(app, mock_session)

    response = await ac.get("/v1/entities")
    assert response.status_code == 200
    data = response.json()
    assert data["items"] == []
    assert data["total"] == 0


@pytest.mark.asyncio
async def test_get_entity_not_found_returns_404(client):
    ac, app = client
    user = _make_current_user()
    _override_auth(app, user)

    # DB returns None for the entity lookup.
    mock_session = AsyncMock()
    mock_execute_result = MagicMock()
    mock_execute_result.scalar_one_or_none.return_value = None
    mock_session.execute = AsyncMock(return_value=mock_execute_result)
    _override_db(app, mock_session)

    missing_id = uuid.uuid4()
    response = await ac.get(f"/v1/entities/{missing_id}")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_merge_entities_requires_partner_or_admin(client):
    ac, app = client
    # User has only 'analyst' role — not 'partner' or 'admin'.
    user = _make_current_user(roles=["analyst"])
    _override_auth(app, user)

    mock_session = AsyncMock()
    _override_db(app, mock_session)

    payload = {
        "source_id": str(uuid.uuid4()),
        "target_id": str(uuid.uuid4()),
        "reason": "duplicate",
    }
    response = await ac.post("/v1/entities/merge", json=payload)
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_merge_entities_succeeds_for_admin(client):
    ac, app = client
    user = _make_current_user(roles=["admin"])
    _override_auth(app, user)

    source = _make_entity_row(canonical_name="Acme Corp")
    target = _make_entity_row(canonical_name="Acme Corporation")

    # DB execute returns both entities for the .in_() query, then empty for mentions.
    mock_session = AsyncMock()

    entities_scalars = MagicMock()
    entities_scalars.all.return_value = [source, target]

    mentions_scalars = MagicMock()
    mentions_scalars.all.return_value = []

    execute_results = [
        MagicMock(scalars=MagicMock(return_value=entities_scalars)),  # fetch entities
        MagicMock(scalars=MagicMock(return_value=mentions_scalars)),  # fetch mentions
    ]
    mock_session.execute = AsyncMock(side_effect=execute_results)
    mock_session.flush = AsyncMock()
    _override_db(app, mock_session)

    payload = {
        "source_id": str(source.id),
        "target_id": str(target.id),
        "reason": "Duplicate entry from data import",
    }
    response = await ac.post("/v1/entities/merge", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["canonical_name"] == "Acme Corporation"


@pytest.mark.asyncio
async def test_list_entities_filtered_by_type(client):
    ac, app = client
    user = _make_current_user()
    _override_auth(app, user)

    founder_entity = _make_entity_row(entity_type="founder", canonical_name="Jane Doe")

    mock_session = AsyncMock()
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = [founder_entity]
    count_result = MagicMock()
    count_result.scalar_one.return_value = 1

    call_count = [0]

    async def execute_side_effect(*args, **kwargs):
        call_count[0] += 1
        if call_count[0] == 1:
            return count_result
        return MagicMock(scalars=MagicMock(return_value=mock_scalars))

    mock_session.execute = AsyncMock(side_effect=execute_side_effect)
    _override_db(app, mock_session)

    response = await ac.get("/v1/entities?type=founder")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["entity_type"] == "founder"
    assert data["items"][0]["canonical_name"] == "Jane Doe"


@pytest.mark.asyncio
async def test_list_entities_requires_auth(client):
    """Calling /v1/entities without any auth override must return 401 or 403."""
    ac, app = client
    # Do NOT install an auth override — the real middleware will reject the
    # missing bearer token (auto_error=True in HTTPBearer).
    app.dependency_overrides.clear()

    response = await ac.get("/v1/entities")
    assert response.status_code in (401, 403)


@pytest.mark.asyncio
async def test_get_entity_returns_data(client):
    """A found entity must be returned with the correct shape."""
    ac, app = client
    user = _make_current_user()
    _override_auth(app, user)

    entity = _make_entity_row()

    mock_session = AsyncMock()
    mock_execute_result = MagicMock()
    mock_execute_result.scalar_one_or_none.return_value = entity
    mock_session.execute = AsyncMock(return_value=mock_execute_result)
    _override_db(app, mock_session)

    response = await ac.get(f"/v1/entities/{entity.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(entity.id)
    assert data["canonical_name"] == entity.canonical_name
    assert data["entity_type"] == entity.entity_type
