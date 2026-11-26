"""Integration tests for the Ingestion API.

These tests spin up the FastAPI app using httpx's AsyncClient and mock out
external dependencies (S3, Kafka, DB) so no real infrastructure is needed.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient


# ---------------------------------------------------------------------------
# Helpers: lightweight stubs for shared/ dependencies
# ---------------------------------------------------------------------------

def _make_current_user(tenant_id: str | None = None) -> MagicMock:
    user = MagicMock()
    user.id = uuid.uuid4()
    user.tenant_id = tenant_id or f"tenant-{uuid.uuid4().hex[:8]}"   # tenant ids are strings
    user.roles = ["analyst"]
    return user


def _make_db_session() -> AsyncMock:
    """Return a mock AsyncSession that supports common ORM operations."""
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.execute = AsyncMock()
    return session


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def tenant_id() -> str:
    return "fund-test-0001"


@pytest.fixture
def current_user(tenant_id: str) -> MagicMock:
    return _make_current_user(tenant_id=tenant_id)


@pytest_asyncio.fixture
async def client(current_user: MagicMock) -> AsyncGenerator[AsyncClient, None]:
    """
    Create an async test client with mocked auth and DB.
    We patch get_current_user and get_db at the dependency level.
    """
    # Import here so patches below take effect before app is wired up
    from app.main import create_app
    from shared.auth.middleware import get_current_user
    from shared.db.session import get_tenant_db

    app = create_app()

    # Build a mock DB session
    db = _make_db_session()
    # Default: no existing jobs / connectors
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_result.scalar_one_or_none.return_value = None
    mock_result.scalar_one.return_value = 0
    db.execute.return_value = mock_result

    async def _override_get_db():
        yield db

    async def _override_get_current_user():
        return current_user

    app.dependency_overrides[get_tenant_db] = _override_get_db
    app.dependency_overrides[get_current_user] = _override_get_current_user

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        yield ac


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_health_endpoint_returns_200(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "ingestion"


@pytest.mark.asyncio
async def test_presign_upload_requires_auth() -> None:
    """Without the auth override the endpoint should reject unauthenticated requests."""
    from app.main import create_app
    from shared.auth.middleware import get_current_user

    app = create_app()

    # Simulate auth failure by raising an HTTPException
    from fastapi import HTTPException

    async def _deny():
        raise HTTPException(status_code=401, detail="Not authenticated")

    app.dependency_overrides[get_current_user] = _deny

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        response = await ac.post(
            "/v1/upload/presign",
            json={"filename": "test.pdf", "content_type": "application/pdf"},
        )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_list_jobs_returns_empty_for_new_tenant(client: AsyncClient) -> None:
    response = await client.get("/v1/ingestion/jobs")
    assert response.status_code == 200
    data = response.json()
    assert "items" in data
    assert data["items"] == []
    assert data["total"] == 0


@pytest.mark.asyncio
async def test_list_connectors_returns_empty(client: AsyncClient) -> None:
    response = await client.get("/v1/connectors")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_create_connector_returns_201(client: AsyncClient, current_user: MagicMock) -> None:
    """Creating a connector should return 201 with the connector data."""
    from shared.db.session import get_tenant_db

    # Build a connector mock that the DB will "return" after refresh
    connector_mock = MagicMock()
    connector_mock.id = uuid.uuid4()
    connector_mock.tenant_id = current_user.tenant_id
    connector_mock.name = "My Drive Connector"
    connector_mock.type = "google_drive"
    connector_mock.config_json = {}
    connector_mock.status = "active"
    connector_mock.last_run_at = None
    connector_mock.created_at = datetime.now(tz=timezone.utc)
    connector_mock.updated_at = datetime.now(tz=timezone.utc)

    # Patch the app we already have in client fixture
    from app.main import create_app
    from shared.auth.middleware import get_current_user

    app = create_app()
    db = _make_db_session()
    db.refresh = AsyncMock(side_effect=lambda obj: None)

    # After db.add + commit + refresh, our connector_mock should be accessible
    # We simulate this by capturing the added object
    added_objects: list = []

    def _capture_add(obj):
        added_objects.append(obj)
        # Inject fields that would come from DB
        obj.id = connector_mock.id
        obj.tenant_id = connector_mock.tenant_id
        obj.created_at = connector_mock.created_at
        obj.updated_at = connector_mock.updated_at

    db.add = MagicMock(side_effect=_capture_add)

    async def _override_get_db():
        yield db

    async def _override_get_current_user():
        return current_user

    app.dependency_overrides[get_tenant_db] = _override_get_db
    app.dependency_overrides[get_current_user] = _override_get_current_user

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        response = await ac.post(
            "/v1/connectors",
            json={"name": "My Drive Connector", "type": "google_drive", "config": {}},
        )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "My Drive Connector"
    assert body["type"] == "google_drive"


@pytest.mark.asyncio
async def test_confirm_upload_triggers_ingestion_job(
    current_user: MagicMock,
) -> None:
    """
    Confirm upload endpoint should create a job and attempt ingestion.
    We mock IngestionService.ingest to avoid S3/Kafka calls.
    """
    from app.main import create_app
    from shared.auth.middleware import get_current_user
    from shared.db.session import get_tenant_db

    app = create_app()
    db = _make_db_session()

    job_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    added_jobs: list = []

    def _capture_add(obj):
        from app.models.ingestion_job import IngestionJob
        if isinstance(obj, IngestionJob):
            obj.id = job_id
            obj.tenant_id = current_user.tenant_id
            obj.connector_id = None
            obj.document_id = None
            obj.status = "pending"
            obj.error = None
            obj.started_at = datetime.now(tz=timezone.utc)
            obj.completed_at = None
            obj.created_at = datetime.now(tz=timezone.utc)
            obj.updated_at = datetime.now(tz=timezone.utc)
            added_jobs.append(obj)

    db.add = MagicMock(side_effect=_capture_add)

    # Mock the document that IngestionService returns
    doc_mock = MagicMock()
    doc_mock.id = doc_id
    doc_mock.status = "parsed"

    async def _override_get_db():
        yield db

    async def _override_get_current_user():
        return current_user

    app.dependency_overrides[get_tenant_db] = _override_get_db
    app.dependency_overrides[get_current_user] = _override_get_current_user

    with patch(
        "app.api.router.IngestionService.ingest",
        new_callable=AsyncMock,
        return_value=doc_mock,
    ):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as ac:
            response = await ac.post(
                "/v1/upload/confirm",
                json={
                    # Must be under the caller's own tenant prefix (F01-T14 ownership check).
                    "s3_key": f"tenants/{current_user.tenant_id}/raw/{uuid.uuid4()}/file.pdf",
                    "source_type": "file_upload",
                    "source_ref": "file.pdf",
                },
            )

    assert response.status_code == 202
    body = response.json()
    assert body["status"] in ("completed", "failed")
    assert "job_id" in body


@pytest.mark.asyncio
async def test_get_job_not_found(client: AsyncClient) -> None:
    missing_id = uuid.uuid4()
    response = await client.get(f"/v1/ingestion/jobs/{missing_id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_jobs_pagination(client: AsyncClient) -> None:
    response = await client.get("/v1/ingestion/jobs?page=1&page_size=10")
    assert response.status_code == 200
    data = response.json()
    assert data["page"] == 1
    assert data["page_size"] == 10
