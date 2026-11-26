"""Records and retrieves step-level execution traces for workflow runs."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.execution_trace import ExecutionTrace


class ExecutionTracer:
    """Append-only trace log for workflow agent execution steps."""

    @staticmethod
    async def record_step(
        workflow_id: UUID,
        agent_name: str,
        step_index: int,
        action: str,
        input_summary: str,
        output_summary: str,
        tokens_used: int,
        duration_ms: int,
        tenant_id: str,
        db: AsyncSession,
    ) -> ExecutionTrace:
        """Persist a single execution step."""
        trace = ExecutionTrace(
            workflow_id=workflow_id,
            agent_name=agent_name,
            step_index=step_index,
            action=action,
            input_summary=input_summary,
            output_summary=output_summary,
            tokens_used=tokens_used,
            duration_ms=duration_ms,
            timestamp=datetime.now(timezone.utc),
            tenant_id=tenant_id,
        )
        db.add(trace)
        await db.flush()
        return trace

    @staticmethod
    async def get_trace(
        workflow_id: UUID, db: AsyncSession, *, tenant_id: str
    ) -> list[ExecutionTrace]:
        """Return the caller's tenant's trace entries for a workflow, ordered by step index.

        specs F01-T14, finding 2 in specs/features/F01-tenant-isolation/design.md §6.2.
        """
        stmt = (
            select(ExecutionTrace)
            .where(ExecutionTrace.workflow_id == workflow_id, ExecutionTrace.tenant_id == tenant_id)
            .order_by(ExecutionTrace.step_index)
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())
