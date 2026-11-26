"""Integration tests for the Approval Service API endpoints."""
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

import pytest
import httpx

from shared.auth.middleware import CurrentUser


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

_TEST_USER = CurrentUser(
    sub="user-1",
    tenant_id="tenant-abc",
    email="user@example.com",
    roles=["partner"],
    name="Test User",
)


@pytest.fixture
def mock_user():
    return _TEST_USER


@pytest.fixture
def app(mock_user):
    """Create the FastAPI app with auth and DB dependencies overridden."""
    from app.main import create_app
    from shared.auth.middleware import get_current_user
    from shared.db.session import get_tenant_db

    application = create_app()

    async def _override_user():
        return mock_user

    async def _override_db():
        db = AsyncMock()
        yield db

    application.dependency_overrides[get_current_user] = _override_user
    application.dependency_overrides[get_tenant_db] = _override_db

    return application


@pytest.fixture
async def client(app):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        yield ac


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_health_returns_200(client):
    """GET /health should return 200 with status ok."""
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "approval"


@pytest.mark.asyncio
async def test_get_queue_returns_list(client):
    """GET /v1/queue should return a list (possibly empty) with 200."""
    with patch(
        "app.api.queue.review_queue.get_queue",
        new=AsyncMock(return_value=[]),
    ):
        resp = await client.get("/v1/queue")

    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_approve_item(client):
    """POST /v1/queue/{item_id}/approve should return the decision."""
    item_id = uuid4()
    now = datetime.now(timezone.utc)

    fake_decision = MagicMock()
    fake_decision.id = uuid4()
    fake_decision.tenant_id = "tenant-abc"
    fake_decision.review_item_id = item_id
    fake_decision.entity_id = uuid4()
    fake_decision.decision = "approved"
    fake_decision.decided_by = "user-1"
    fake_decision.comment = "LGTM"
    fake_decision.override_reason = None
    fake_decision.decided_at = now
    fake_decision.created_at = now

    fake_item = MagicMock()
    fake_item.id = item_id
    fake_item.tenant_id = "tenant-abc"
    fake_item.entity_type = "startup"
    fake_item.entity_id = fake_decision.entity_id
    fake_item.action_type = "advance_to_diligence"
    published = []

    with (
        patch("app.api.queue._publisher", return_value=lambda *a: published.append(a)),
        patch(
            "app.api.queue.approval_gateway.approve",
            new=AsyncMock(return_value=fake_decision),
        ),
        patch(
            "app.api.queue.review_queue.get_item",
            new=AsyncMock(return_value=fake_item),
        ),
        patch(
            "app.api.queue.notification_service.notify_requester",
            new=AsyncMock(),
        ),
    ):
        resp = await client.post(
            f"/v1/queue/{item_id}/approve",
            json={"decision": "approved", "comment": "LGTM"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["decision"] == "approved"
    assert body["decided_by"] == "user-1"
    assert body["comment"] == "LGTM"
    topic, event, key = published[0]          # the owning service is told (F02-T05)
    assert str(topic) == "vc.approval.decided" and event.decision == "approved" and key == str(fake_item.entity_id)
