"""Unit tests for DecisionHistory service."""
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.core.decision_history import DecisionHistory
from app.models.decision import Decision


@pytest.fixture
def history():
    return DecisionHistory()


@pytest.fixture
def tenant_id():
    return "tenant-abc"


@pytest.fixture
def mock_db():
    db = AsyncMock()
    return db


# --------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_decisions_for_entity(history, mock_db, tenant_id):
    """get_decisions_for_entity should return a list of Decision objects ordered by decided_at desc."""
    entity_id = uuid4()

    dec1 = MagicMock(spec=Decision)
    dec2 = MagicMock(spec=Decision)

    scalars_mock = MagicMock()
    scalars_mock.all.return_value = [dec1, dec2]

    result_mock = MagicMock()
    result_mock.scalars.return_value = scalars_mock

    mock_db.execute = AsyncMock(return_value=result_mock)

    result = await history.get_decisions_for_entity(
        entity_id=entity_id,
        db=mock_db,
        tenant_id=tenant_id,
    )

    assert isinstance(result, list)
    assert len(result) == 2
    assert result[0] is dec1
    assert result[1] is dec2
    mock_db.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_override_rate_calculation(history, mock_db, tenant_id):
    """get_override_rate should compute (overrides / total) * 100."""
    # Simulate two DB calls: total = 10, overrides = 3
    total_result = MagicMock()
    total_result.scalar.return_value = 10

    override_result = MagicMock()
    override_result.scalar.return_value = 3

    mock_db.execute = AsyncMock(side_effect=[total_result, override_result])

    rate = await history.get_override_rate(db=mock_db, tenant_id=tenant_id, days=30)

    assert rate == pytest.approx(30.0)
    assert mock_db.execute.await_count == 2


@pytest.mark.asyncio
async def test_override_rate_zero_when_no_decisions(history, mock_db, tenant_id):
    """get_override_rate should return 0.0 when there are no decisions."""
    total_result = MagicMock()
    total_result.scalar.return_value = 0

    mock_db.execute = AsyncMock(return_value=total_result)

    rate = await history.get_override_rate(db=mock_db, tenant_id=tenant_id, days=30)

    assert rate == 0.0
