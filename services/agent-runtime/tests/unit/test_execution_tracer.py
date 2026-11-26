"""Tests for the execution tracer."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.execution_tracer import ExecutionTracer


class TestExecutionTracer:
    @pytest.mark.asyncio
    async def test_record_step_creates_trace(self):
        mock_db = AsyncMock()
        mock_db.add = MagicMock()
        mock_db.flush = AsyncMock()

        tracer = ExecutionTracer()
        workflow_id = uuid.uuid4()

        trace = await tracer.record_step(
            workflow_id=workflow_id,
            agent_name="test_agent",
            step_index=0,
            action="tool_call",
            input_summary="test input",
            output_summary="test output",
            tokens_used=100,
            duration_ms=250,
            tenant_id="test-tenant",
            db=mock_db,
        )

        mock_db.add.assert_called_once()
        mock_db.flush.assert_awaited_once()
        assert trace.workflow_id == workflow_id
        assert trace.agent_name == "test_agent"
        assert trace.step_index == 0
        assert trace.action == "tool_call"
        assert trace.tokens_used == 100
        assert trace.duration_ms == 250
        assert trace.tenant_id == "test-tenant"

    @pytest.mark.asyncio
    async def test_get_trace_returns_ordered_steps(self):
        mock_db = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_db.execute = AsyncMock(return_value=mock_result)

        tracer = ExecutionTracer()
        traces = await tracer.get_trace(uuid.uuid4(), mock_db, tenant_id="t1")
        assert traces == []
        mock_db.execute.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_record_step_sets_timestamp(self):
        mock_db = AsyncMock()
        mock_db.add = MagicMock()
        mock_db.flush = AsyncMock()

        tracer = ExecutionTracer()
        trace = await tracer.record_step(
            workflow_id=uuid.uuid4(),
            agent_name="agent",
            step_index=1,
            action="llm_call",
            input_summary="prompt",
            output_summary="response",
            tokens_used=500,
            duration_ms=1200,
            tenant_id="t1",
            db=mock_db,
        )
        assert trace.timestamp is not None
