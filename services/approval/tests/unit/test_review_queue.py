"""Unit tests for ReviewQueue service."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.core.review_queue import ReviewQueue
from app.models.review_item import ReviewItem
from app.schemas.review_item import ReviewItemCreate


@pytest.fixture
def queue():
    return ReviewQueue()


@pytest.fixture
def tenant_id():
    return "tenant-abc"


@pytest.fixture
def mock_db():
    db = AsyncMock()
    return db


def _make_review_item_create(**overrides) -> ReviewItemCreate:
    defaults = dict(
        entity_id=uuid4(),
        entity_type="startup",
        action_type="advance_to_diligence",
        priority=2,
        title="Review startup X",
        description="Please review",
        context_json=None,
        assigned_roles=["partner"],
        assigned_to=None,
        requested_by="user-1",
        expires_at=None,
    )
    defaults.update(overrides)
    return ReviewItemCreate(**defaults)


def _make_review_item(
    *,
    priority: int = 3,
    status: str = "pending",
    assigned_roles: list[str] | None = None,
    created_at: datetime | None = None,
    expires_at: datetime | None = None,
) -> MagicMock:
    item = MagicMock(spec=ReviewItem)
    item.id = uuid4()
    item.priority = priority
    item.status = status
    item.assigned_roles = assigned_roles or ["partner"]
    item.created_at = created_at or datetime.now(timezone.utc)
    item.expires_at = expires_at
    item.tenant_id = "tenant-abc"
    return item


# --------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_item_returns_review_item(queue, mock_db, tenant_id):
    """create_item should add an item to the session, flush, refresh, and return it."""
    data = _make_review_item_create()

    # After flush + refresh, the item is the one that was added
    added_items: list = []

    def capture_add(obj):
        added_items.append(obj)

    mock_db.add = capture_add
    mock_db.flush = AsyncMock()
    mock_db.refresh = AsyncMock()

    result = await queue.create_item(data=data, db=mock_db, tenant_id=tenant_id)

    assert isinstance(result, ReviewItem)
    assert result.entity_id == data.entity_id
    assert result.entity_type == data.entity_type
    assert result.status == "pending"
    assert result.priority == data.priority
    assert result.tenant_id == tenant_id
    assert result.assigned_roles == data.assigned_roles
    assert result.requested_by == data.requested_by

    mock_db.flush.assert_awaited_once()
    mock_db.refresh.assert_awaited_once_with(result)


@pytest.mark.asyncio
async def test_get_queue_filters_by_role(queue, mock_db, tenant_id):
    """get_queue should only return items whose assigned_roles overlap with the given roles."""
    item_partner = _make_review_item(assigned_roles=["partner"])
    item_analyst = _make_review_item(assigned_roles=["analyst"])
    item_both = _make_review_item(assigned_roles=["partner", "analyst"])

    scalars_mock = MagicMock()
    scalars_mock.all.return_value = [item_partner, item_analyst, item_both]

    result_mock = MagicMock()
    result_mock.scalars.return_value = scalars_mock

    mock_db.execute = AsyncMock(return_value=result_mock)

    # Only request "partner" role
    items = await queue.get_queue(
        db=mock_db,
        tenant_id=tenant_id,
        roles=["partner"],
        status="pending",
    )

    assert item_partner in items
    assert item_analyst not in items
    assert item_both in items
    assert len(items) == 2


@pytest.mark.asyncio
async def test_queue_ordered_by_priority(queue, mock_db, tenant_id):
    """get_queue should return items ordered by priority (ascending) from the DB query."""
    item_high = _make_review_item(priority=1, assigned_roles=["partner"])
    item_mid = _make_review_item(priority=3, assigned_roles=["partner"])
    item_low = _make_review_item(priority=5, assigned_roles=["partner"])

    # Simulate DB returning items already ordered by priority asc
    scalars_mock = MagicMock()
    scalars_mock.all.return_value = [item_high, item_mid, item_low]

    result_mock = MagicMock()
    result_mock.scalars.return_value = scalars_mock

    mock_db.execute = AsyncMock(return_value=result_mock)

    items = await queue.get_queue(
        db=mock_db,
        tenant_id=tenant_id,
        roles=["partner"],
        status="pending",
    )

    assert len(items) == 3
    assert items[0] is item_high
    assert items[1] is item_mid
    assert items[2] is item_low


@pytest.mark.asyncio
async def test_expire_stale_items(queue, mock_db, tenant_id):
    """expire_stale_items should execute an update and return the rowcount."""
    result_mock = MagicMock()
    result_mock.rowcount = 5

    mock_db.execute = AsyncMock(return_value=result_mock)

    expired_count = await queue.expire_stale_items(db=mock_db, tenant_id=tenant_id)

    assert expired_count == 5
    mock_db.execute.assert_awaited_once()
