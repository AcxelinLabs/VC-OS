from datetime import datetime

from sqlalchemy import Column, DateTime, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID

from shared.models.base import TenantAwareBase


class ExecutionTrace(TenantAwareBase):
    __tablename__ = "execution_traces"

    workflow_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    agent_name = Column(String(100), nullable=False)
    step_index = Column(Integer, nullable=False)
    action = Column(
        String(50),
        nullable=False,
        comment="tool_call | llm_call | checkpoint | error",
    )
    input_summary = Column(Text, nullable=False, default="")
    output_summary = Column(Text, nullable=False, default="")
    tokens_used = Column(Integer, nullable=False, default=0)
    duration_ms = Column(Integer, nullable=False, default=0)
    timestamp = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_execution_traces_workflow_step", "workflow_id", "step_index"),
    )
