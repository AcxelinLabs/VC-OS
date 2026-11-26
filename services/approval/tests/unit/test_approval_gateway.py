"""Unit tests for ApprovalGateway service."""
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.core.approval_gateway import ApprovalGateway
from app.models.decision import Decision
from app.models.review_item import ReviewItem


@pytest.fixture
def gateway():
    return ApprovalGateway()


@pytest.fixture
def tenant_id():
    return "tenant-abc"


@pytest.fixture
def mock_db():
    db = AsyncMock()
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    return db


def _make_pending_item(assigned_roles: list[str] | None = None) -> MagicMock:
    item = MagicMock(spec=ReviewItem)
    item.id = uuid4()
    item.entity_id = uuid4()
    item.status = "pending"
    item.assigned_roles = assigned_roles or ["partner"]
    item.tenant_id = "tenant-abc"
    return item


# --------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_approve_creates_decision_and_updates_status(gateway, mock_db, tenant_id):
    """approve() should create a Decision with decision='approved' and set item status."""
    item = _make_pending_item(assigned_roles=["partner"])

    with patch.object(gateway._queue, "get_item", new=AsyncMock(return_value=item)):
        added_objects: list = []
        mock_db.add = lambda obj: added_objects.append(obj)

        decision = await gateway.approve(
            item_id=item.id,
            user_id="user-1",
            user_roles=["partner"],
            comment="Looks good",
            db=mock_db,
            tenant_id=tenant_id,
        )

    assert isinstance(decision, Decision)
    assert decision.decision == "approved"
    assert decision.decided_by == "user-1"
    assert decision.comment == "Looks good"
    assert decision.review_item_id == item.id
    assert decision.entity_id == item.entity_id
    assert item.status == "approved"
    mock_db.flush.assert_awaited_once()
    mock_db.refresh.assert_awaited_once_with(decision)


@pytest.mark.asyncio
async def test_reject_creates_decision_and_updates_status(gateway, mock_db, tenant_id):
    """reject() should create a Decision with decision='rejected' and set item status."""
    item = _make_pending_item(assigned_roles=["partner"])

    with patch.object(gateway._queue, "get_item", new=AsyncMock(return_value=item)):
        mock_db.add = MagicMock()

        decision = await gateway.reject(
            item_id=item.id,
            user_id="user-2",
            user_roles=["partner"],
            comment="Not ready",
            db=mock_db,
            tenant_id=tenant_id,
        )

    assert isinstance(decision, Decision)
    assert decision.decision == "rejected"
    assert decision.decided_by == "user-2"
    assert item.status == "rejected"


@pytest.mark.asyncio
async def test_request_revision_creates_decision(gateway, mock_db, tenant_id):
    """request_revision() should create a Decision with decision='revision_requested'."""
    item = _make_pending_item(assigned_roles=["analyst"])

    with patch.object(gateway._queue, "get_item", new=AsyncMock(return_value=item)):
        mock_db.add = MagicMock()

        decision = await gateway.request_revision(
            item_id=item.id,
            user_id="user-3",
            user_roles=["analyst"],
            comment="Needs more data",
            db=mock_db,
            tenant_id=tenant_id,
        )

    assert isinstance(decision, Decision)
    assert decision.decision == "revision_requested"
    assert decision.decided_by == "user-3"
    assert decision.comment == "Needs more data"
    assert item.status == "revision_requested"


@pytest.mark.asyncio
async def test_decision_records_are_immutable(gateway, mock_db, tenant_id):
    """Once a review item has been decided, further decisions should be rejected (409 Conflict)."""
    item = _make_pending_item(assigned_roles=["partner"])
    # First approval succeeds
    with patch.object(gateway._queue, "get_item", new=AsyncMock(return_value=item)):
        mock_db.add = MagicMock()

        await gateway.approve(
            item_id=item.id,
            user_id="user-1",
            user_roles=["partner"],
            comment="Approved",
            db=mock_db,
            tenant_id=tenant_id,
        )

    # Item status is now "approved" (not "pending")
    assert item.status == "approved"

    # A second decision attempt should raise 409 because item.status != "pending"
    with patch.object(gateway._queue, "get_item", new=AsyncMock(return_value=item)):
        with pytest.raises(HTTPException) as exc_info:
            await gateway.reject(
                item_id=item.id,
                user_id="user-2",
                user_roles=["partner"],
                comment="Too late",
                db=mock_db,
                tenant_id=tenant_id,
            )

        assert exc_info.value.status_code == 409
