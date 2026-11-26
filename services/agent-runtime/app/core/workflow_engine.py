"""Workflow orchestration engine — dispatches, tracks state, enforces budgets."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pydantic import ValidationError

from app.core.agent_guard import AgentActionBlocked, AgentCaller
from app.core.execution_tracer import ExecutionTracer

# The handlers are looked up by name in this module's globals() (see _HANDLER_NAMES and
# run_workflow) so tests can patch ``app.core.workflow_engine.<handler>``. Linters cannot
# see that use: keep the noqa. (On 2026-11-15 an automatic unused-import fix removed this
# import and every workflow failed; the agent-runtime suite caught it.)
from app.core.workflow_handlers import (  # noqa: F401
    CONFIG_MODELS,
    full_diligence_workflow,
    market_scan_workflow,
    portfolio_health_workflow,
    startup_intake_workflow,
)
from app.models.workflow import Workflow
from app.schemas.workflow import WorkflowStatus

_VALID_TYPES = {
    "startup_intake",
    "full_diligence",
    "portfolio_health",
    "market_scan",
}

# Handler *names*, resolved at call time: a dict of function objects captured the
# originals at import, so patching e.g. `startup_intake_workflow` in tests (or any
# runtime override) had no effect. Fixed 2026-11-15, SYS-T15.
_HANDLER_NAMES = {
    "startup_intake": "startup_intake_workflow",
    "full_diligence": "full_diligence_workflow",
    "portfolio_health": "portfolio_health_workflow",
    "market_scan": "market_scan_workflow",
}


class WorkflowEngine:
    """Orchestrates workflow lifecycle: creation, dispatch, cancellation, status."""

    def __init__(self) -> None:
        self.tracer = ExecutionTracer()

    async def run_workflow(
        self,
        workflow_type: str,
        startup_id: UUID | None,
        tenant_id: str,
        triggered_by: str,
        config: dict,
        db: AsyncSession,
        *,
        auth_token: str,
        transport=None,
    ) -> Workflow:
        """Validate, create the workflow record, run the handler through the agent guard.

        ``auth_token`` is the initiating user's bearer token; it is forwarded to the services
        (F02-NR-10) and never stored. Raises ValueError for an unknown type, a missing
        startup_id or an invalid config (unknown keys such as ``service_base_url`` included).
        """
        if workflow_type not in _VALID_TYPES:
            raise ValueError(f"Unknown workflow type: {workflow_type}. Must be one of {sorted(_VALID_TYPES)}")
        if startup_id is None:
            raise ValueError("startup_id is required for every workflow type")
        try:
            parsed = CONFIG_MODELS[workflow_type].model_validate(config or {})
        except ValidationError as exc:
            problems = "; ".join(f"{'.'.join(str(p) for p in e['loc']) or 'config'}: {e['msg']}" for e in exc.errors())
            raise ValueError(f"Invalid config for {workflow_type}: {problems}") from None

        workflow = Workflow(
            workflow_type=workflow_type,
            status="pending",
            startup_id=startup_id,
            triggered_by=triggered_by,
            config_json=parsed.model_dump(),
            tenant_id=tenant_id,
        )
        db.add(workflow)
        await db.flush()

        workflow.status = "running"
        workflow.started_at = datetime.now(timezone.utc)
        await db.flush()

        context = {
            "tenant_id": tenant_id,
            "workflow_id": workflow.id,
            "tracer": self.tracer,
            "db": db,
            "auth_token": auth_token,
        }
        caller = AgentCaller(workflow_type=workflow_type, context=context, transport=transport)

        handler = globals()[_HANDLER_NAMES[workflow_type]]
        try:
            result = await handler(startup_id, parsed, caller)
            workflow.status = "completed"
            workflow.config_json = {**parsed.model_dump(), "_result": result}
        except AgentActionBlocked as blocked:
            workflow.status = "failed"
            workflow.error = f"blocked by agent guard: {blocked.code}"
        except Exception as exc:  # noqa: BLE001 — recorded on the workflow, details in the trace
            workflow.status = "failed"
            code = getattr(getattr(exc, "response", None), "status_code", None)
            workflow.error = f"{type(exc).__name__}" + (f" (HTTP {code})" if code else "")
        workflow.completed_at = datetime.now(timezone.utc)

        await db.flush()
        return workflow

    async def cancel_workflow(self, workflow_id: UUID, db: AsyncSession, *, tenant_id: str) -> bool:
        """Cancel a running or pending workflow of the caller's tenant. Returns True if cancelled.

        tenant_id is required: a workflow of another tenant is treated as not found
        (specs F01-T14, finding 3 in specs/features/F01-tenant-isolation/design.md §6.2).
        """
        stmt = select(Workflow).where(Workflow.id == workflow_id, Workflow.tenant_id == tenant_id)
        result = await db.execute(stmt)
        workflow = result.scalar_one_or_none()
        if workflow is None:
            return False
        if workflow.status not in ("pending", "running"):
            return False
        workflow.status = "cancelled"
        workflow.completed_at = datetime.now(timezone.utc)
        await db.flush()
        return True

    async def get_status(
        self, workflow_id: UUID, db: AsyncSession, *, tenant_id: str
    ) -> WorkflowStatus | None:
        """Return the status of a workflow of the caller's tenant (None if absent or foreign).

        specs F01-T14, finding 1 in specs/features/F01-tenant-isolation/design.md §6.2.
        """
        stmt = select(Workflow).where(Workflow.id == workflow_id, Workflow.tenant_id == tenant_id)
        result = await db.execute(stmt)
        workflow = result.scalar_one_or_none()
        if workflow is None:
            return None
        return WorkflowStatus(
            id=workflow.id,
            workflow_type=workflow.workflow_type,
            status=workflow.status,
            started_at=workflow.started_at,
            completed_at=workflow.completed_at,
            error=workflow.error,
        )
