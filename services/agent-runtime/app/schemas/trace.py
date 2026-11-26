from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class ExecutionTraceRead(BaseModel):
    id: UUID
    workflow_id: UUID
    agent_name: str
    step_index: int
    action: str
    input_summary: str
    output_summary: str
    tokens_used: int
    duration_ms: int
    timestamp: datetime

    model_config = {"from_attributes": True}
