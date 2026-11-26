"""F01-T14: workflow status / trace / cancel must be scoped to the caller's tenant.

These tests capture the SQL statement each method sends and assert that its WHERE
clause filters by the tenant passed in. They do not prove database-level isolation
(that is RLS, F01-T05); they prove the application query is tenant-scoped.
"""

import inspect
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.execution_tracer import ExecutionTracer
from app.core.workflow_engine import WorkflowEngine


def _db_returning(value):
    db = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    result.scalars.return_value.all.return_value = [] if value is None else [value]
    db.execute = AsyncMock(return_value=result)
    db.flush = AsyncMock()
    return db


def _sent_statement(db):
    db.execute.assert_awaited_once()
    stmt = db.execute.await_args.args[0]
    compiled = stmt.compile()
    return str(compiled), list(compiled.params.values())


class TestRequiredTenantArgument:
    @pytest.mark.parametrize(
        "func",
        [WorkflowEngine.get_status, WorkflowEngine.cancel_workflow, ExecutionTracer.get_trace],
    )
    def test_tenant_id_is_required_keyword(self, func):
        param = inspect.signature(func).parameters["tenant_id"]
        assert param.kind is inspect.Parameter.KEYWORD_ONLY
        assert param.default is inspect.Parameter.empty

    @pytest.mark.asyncio
    async def test_get_status_without_tenant_raises(self):
        with pytest.raises(TypeError):
            await WorkflowEngine().get_status(uuid.uuid4(), _db_returning(None))  # type: ignore[call-arg]


class TestStatementsFilterByTenant:
    @pytest.mark.asyncio
    async def test_get_status_filters_by_tenant(self):
        db = _db_returning(None)
        await WorkflowEngine().get_status(uuid.uuid4(), db, tenant_id="tenant-a")
        sql, params = _sent_statement(db)
        assert "workflows.tenant_id" in sql
        assert "tenant-a" in params

    @pytest.mark.asyncio
    async def test_cancel_filters_by_tenant(self):
        db = _db_returning(None)
        await WorkflowEngine().cancel_workflow(uuid.uuid4(), db, tenant_id="tenant-a")
        sql, params = _sent_statement(db)
        assert "workflows.tenant_id" in sql
        assert "tenant-a" in params

    @pytest.mark.asyncio
    async def test_get_trace_filters_by_tenant(self):
        db = _db_returning(None)
        await ExecutionTracer.get_trace(uuid.uuid4(), db, tenant_id="tenant-a")
        sql, params = _sent_statement(db)
        assert "execution_traces.tenant_id" in sql
        assert "tenant-a" in params


class TestForeignWorkflowBehavesAsMissing:
    @pytest.mark.asyncio
    async def test_cancel_foreign_workflow_returns_false_and_changes_nothing(self):
        # The tenant filter means another tenant's row is never returned.
        db = _db_returning(None)
        assert await WorkflowEngine().cancel_workflow(uuid.uuid4(), db, tenant_id="tenant-b") is False
        db.flush.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_status_of_foreign_workflow_is_none(self):
        db = _db_returning(None)
        assert await WorkflowEngine().get_status(uuid.uuid4(), db, tenant_id="tenant-b") is None
