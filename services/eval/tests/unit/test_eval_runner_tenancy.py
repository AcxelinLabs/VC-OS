"""F01-T14 finding 4: eval datasets must be loaded only for the caller's tenant."""

import inspect
import os
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

# shared.llm.client builds a module-level router that reads this at import time.
os.environ.setdefault("ANTHROPIC_API_KEY", "test-dummy-key-not-used")

from app.core.eval_runner import _load_dataset  # noqa: E402


def _session_returning(value):
    session = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    session.execute = AsyncMock(return_value=result)
    return session


def test_tenant_id_is_required_keyword():
    param = inspect.signature(_load_dataset).parameters["tenant_id"]
    assert param.kind is inspect.Parameter.KEYWORD_ONLY
    assert param.default is inspect.Parameter.empty


@pytest.mark.asyncio
async def test_statement_filters_by_tenant():
    session = _session_returning(MagicMock())
    await _load_dataset(session, uuid.uuid4(), tenant_id="tenant-a")
    stmt = session.execute.await_args.args[0]
    compiled = stmt.compile()
    assert "eval_datasets.tenant_id" in str(compiled)
    assert "tenant-a" in compiled.params.values()


@pytest.mark.asyncio
async def test_foreign_dataset_is_not_found():
    # With the tenant filter, another tenant's dataset yields no row.
    session = _session_returning(None)
    with pytest.raises(ValueError, match="not found"):
        await _load_dataset(session, uuid.uuid4(), tenant_id="tenant-b")
