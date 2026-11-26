import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import get_tenant_db
from shared.llm.guard.deps import caller_bearer_token

from app.core.execution_tracer import ExecutionTracer
from app.core.workflow_engine import WorkflowEngine
from app.schemas.trace import ExecutionTraceRead
from app.schemas.workflow import WorkflowRead, WorkflowRunRequest, WorkflowStatus

router = APIRouter()
engine = WorkflowEngine()
tracer = ExecutionTracer()


@router.post("/v1/workflows/run", response_model=WorkflowRead, status_code=status.HTTP_201_CREATED)
async def run_workflow(
    body: WorkflowRunRequest,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    """Run a workflow. Service calls carry the caller's own token and are limited to the
    workflow type's allow-list (F02-NR-10); privileged actions are never called (NR-11)."""
    try:
        workflow = await engine.run_workflow(
            workflow_type=body.workflow_type,
            startup_id=body.startup_id,
            tenant_id=user.tenant_id,
            triggered_by=user.sub,
            config=body.config,
            db=db,
            auth_token=caller_bearer_token(request),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return workflow


@router.get("/v1/workflows/{workflow_id}/status", response_model=WorkflowStatus)
async def get_workflow_status(
    workflow_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    """Get the current status of a workflow."""
    result = await engine.get_status(workflow_id, db, tenant_id=user.tenant_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found")
    return result


@router.get("/v1/workflows/{workflow_id}/trace", response_model=list[ExecutionTraceRead])
async def get_workflow_trace(
    workflow_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    """Get the full execution trace for a workflow."""
    traces = await tracer.get_trace(workflow_id, db, tenant_id=user.tenant_id)
    return traces


@router.post("/v1/workflows/{workflow_id}/cancel")
async def cancel_workflow(
    workflow_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    """Cancel a running or pending workflow."""
    cancelled = await engine.cancel_workflow(workflow_id, db, tenant_id=user.tenant_id)
    if not cancelled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workflow not found or not in a cancellable state",
        )
    return {"cancelled": True, "workflow_id": str(workflow_id)}
