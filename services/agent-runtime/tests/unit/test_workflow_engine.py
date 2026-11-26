"""Tests for the workflow engine — state transitions, budget enforcement, cancellation."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.workflow_engine import WorkflowEngine


def _make_mock_db():
    """Create a mock async DB session."""
    db = AsyncMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    return db


class TestWorkflowEngineRunWorkflow:
    @pytest.mark.asyncio
    async def test_invalid_workflow_type_raises(self):
        engine = WorkflowEngine()
        db = _make_mock_db()
        with pytest.raises(ValueError, match="Unknown workflow type"):
            await engine.run_workflow(
                workflow_type="invalid_type",
                startup_id=None,
                tenant_id="t1",
                triggered_by="user-1",
                config={},
                db=db,
                auth_token="tok",
            )

    @pytest.mark.asyncio
    @patch("app.core.workflow_engine.startup_intake_workflow", new_callable=AsyncMock)
    async def test_successful_workflow_sets_completed(self, mock_handler):
        mock_handler.return_value = {"steps_completed": 4}
        engine = WorkflowEngine()
        db = _make_mock_db()

        workflow = await engine.run_workflow(
            workflow_type="startup_intake",
            startup_id=uuid.uuid4(),
            tenant_id="t1",
            triggered_by="user-1",
            config={"startup_name": "Acme"},
            db=db,
            auth_token="tok",
        )

        assert workflow.status == "completed"
        assert workflow.started_at is not None
        assert workflow.completed_at is not None
        assert workflow.error is None
        mock_handler.assert_awaited_once()

    @pytest.mark.asyncio
    @patch("app.core.workflow_engine.full_diligence_workflow", new_callable=AsyncMock)
    async def test_failed_workflow_sets_error(self, mock_handler):
        mock_handler.side_effect = RuntimeError("Service unavailable")
        engine = WorkflowEngine()
        db = _make_mock_db()

        workflow = await engine.run_workflow(
            workflow_type="full_diligence",
            startup_id=uuid.uuid4(),
            tenant_id="t1",
            triggered_by="user-1",
            config={"startup_name": "Acme", "sector": "robotics", "stage": "seed"},
            db=db,
            auth_token="tok",
        )

        assert workflow.status == "failed"
        # error type only: messages of service errors can contain internal URLs
        assert workflow.error == "RuntimeError"
        assert workflow.completed_at is not None

    @pytest.mark.asyncio
    @patch("app.core.workflow_engine.portfolio_health_workflow", new_callable=AsyncMock)
    async def test_workflow_transitions_through_states(self, mock_handler):
        """Verify pending -> running -> completed state transitions."""
        states_seen = []

        original_flush = AsyncMock()

        async def tracking_flush():
            # The workflow object is the first call to db.add
            if db.add.call_count > 0:
                wf = db.add.call_args_list[0][0][0]
                states_seen.append(wf.status)
            await original_flush()

        mock_handler.return_value = {"steps_completed": 3}
        engine = WorkflowEngine()
        db = _make_mock_db()
        db.flush = tracking_flush

        workflow = await engine.run_workflow(
            workflow_type="portfolio_health",
            startup_id=uuid.uuid4(),
            tenant_id="t1",
            triggered_by="user-1",
            config={},
            db=db,
            auth_token="tok",
        )

        # Final state
        assert workflow.status == "completed"
        # Should have seen running state during transitions
        assert "running" in states_seen

    @pytest.mark.asyncio
    @patch("app.core.workflow_engine.market_scan_workflow", new_callable=AsyncMock)
    async def test_market_scan_workflow_dispatches(self, mock_handler):
        mock_handler.return_value = {"steps_completed": 3}
        engine = WorkflowEngine()
        db = _make_mock_db()

        workflow = await engine.run_workflow(
            workflow_type="market_scan",
            startup_id=uuid.uuid4(),
            tenant_id="t1",
            triggered_by="user-1",
            config={"startup_name": "Acme", "sector": "fintech", "stage": "seed"},
            db=db,
            auth_token="tok",
        )

        assert workflow.status == "completed"
        mock_handler.assert_awaited_once()


class TestWorkflowEngineCancelWorkflow:
    @pytest.mark.asyncio
    async def test_cancel_running_workflow(self):
        engine = WorkflowEngine()
        db = AsyncMock()

        mock_workflow = MagicMock()
        mock_workflow.status = "running"

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_workflow
        db.execute = AsyncMock(return_value=mock_result)
        db.flush = AsyncMock()

        result = await engine.cancel_workflow(uuid.uuid4(), db, tenant_id="t1")
        assert result is True
        assert mock_workflow.status == "cancelled"

    @pytest.mark.asyncio
    async def test_cancel_pending_workflow(self):
        engine = WorkflowEngine()
        db = AsyncMock()

        mock_workflow = MagicMock()
        mock_workflow.status = "pending"

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_workflow
        db.execute = AsyncMock(return_value=mock_result)
        db.flush = AsyncMock()

        result = await engine.cancel_workflow(uuid.uuid4(), db, tenant_id="t1")
        assert result is True
        assert mock_workflow.status == "cancelled"

    @pytest.mark.asyncio
    async def test_cancel_completed_workflow_returns_false(self):
        engine = WorkflowEngine()
        db = AsyncMock()

        mock_workflow = MagicMock()
        mock_workflow.status = "completed"

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_workflow
        db.execute = AsyncMock(return_value=mock_result)

        result = await engine.cancel_workflow(uuid.uuid4(), db, tenant_id="t1")
        assert result is False

    @pytest.mark.asyncio
    async def test_cancel_nonexistent_workflow_returns_false(self):
        engine = WorkflowEngine()
        db = AsyncMock()

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        db.execute = AsyncMock(return_value=mock_result)

        result = await engine.cancel_workflow(uuid.uuid4(), db, tenant_id="t1")
        assert result is False


class TestWorkflowEngineGetStatus:
    @pytest.mark.asyncio
    async def test_get_status_found(self):
        engine = WorkflowEngine()
        db = AsyncMock()

        mock_workflow = MagicMock()
        mock_workflow.id = uuid.uuid4()
        mock_workflow.workflow_type = "startup_intake"
        mock_workflow.status = "running"
        mock_workflow.started_at = None
        mock_workflow.completed_at = None
        mock_workflow.error = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_workflow
        db.execute = AsyncMock(return_value=mock_result)

        status = await engine.get_status(mock_workflow.id, db, tenant_id="t1")
        assert status is not None
        assert status.workflow_type == "startup_intake"
        assert status.status == "running"

    @pytest.mark.asyncio
    async def test_get_status_not_found(self):
        engine = WorkflowEngine()
        db = AsyncMock()

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        db.execute = AsyncMock(return_value=mock_result)

        status = await engine.get_status(uuid.uuid4(), db, tenant_id="t1")
        assert status is None
