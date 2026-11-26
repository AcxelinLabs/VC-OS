"""Unit tests for AnnotationService."""
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.core.annotation_service import AnnotationService
from app.models.annotation import Annotation


@pytest.fixture
def service():
    return AnnotationService()


@pytest.fixture
def tenant_id():
    return "tenant-abc"


@pytest.fixture
def mock_db():
    db = AsyncMock()
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    return db


# --------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_add_annotation(service, mock_db, tenant_id):
    """add_annotation should create an Annotation, flush, refresh, and return it."""
    review_item_id = uuid4()
    added_objects: list = []
    mock_db.add = lambda obj: added_objects.append(obj)

    result = await service.add_annotation(
        review_item_id=review_item_id,
        author_id="user-1",
        content="This needs attention",
        annotation_type="comment",
        db=mock_db,
        tenant_id=tenant_id,
    )

    assert isinstance(result, Annotation)
    assert result.review_item_id == review_item_id
    assert result.author_id == "user-1"
    assert result.content == "This needs attention"
    assert result.annotation_type == "comment"
    assert result.tenant_id == tenant_id

    mock_db.flush.assert_awaited_once()
    mock_db.refresh.assert_awaited_once_with(result)


@pytest.mark.asyncio
async def test_get_annotations_returns_list(service, mock_db, tenant_id):
    """get_annotations should return a list of Annotation objects for the given review item."""
    review_item_id = uuid4()

    ann1 = MagicMock(spec=Annotation)
    ann2 = MagicMock(spec=Annotation)

    scalars_mock = MagicMock()
    scalars_mock.all.return_value = [ann1, ann2]

    result_mock = MagicMock()
    result_mock.scalars.return_value = scalars_mock

    mock_db.execute = AsyncMock(return_value=result_mock)

    result = await service.get_annotations(
        review_item_id=review_item_id,
        db=mock_db,
        tenant_id=tenant_id,
    )

    assert isinstance(result, list)
    assert len(result) == 2
    assert result[0] is ann1
    assert result[1] is ann2
    mock_db.execute.assert_awaited_once()
