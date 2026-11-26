from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class WorkflowCreate(BaseModel):
    workflow_type: str = Field(
        ...,
        description="One of: startup_intake, full_diligence, portfolio_health, market_scan",
    )
    startup_id: UUID | None = None
    config: dict = Field(default_factory=dict)


class WorkflowRead(BaseModel):
    id: UUID
    workflow_type: str
    status: str
    startup_id: UUID | None
    triggered_by: str
    config_json: dict
    started_at: datetime | None
    completed_at: datetime | None
    error: str | None
    tenant_id: str
    created_at: datetime

    model_config = {"from_attributes": True}


class WorkflowStatus(BaseModel):
    id: UUID
    workflow_type: str
    status: str
    started_at: datetime | None
    completed_at: datetime | None
    error: str | None

    model_config = {"from_attributes": True}


class WorkflowRunRequest(BaseModel):
    workflow_type: str = Field(
        ...,
        description="One of: startup_intake, full_diligence, portfolio_health, market_scan",
    )
    startup_id: UUID | None = None
    config: dict = Field(default_factory=dict)
