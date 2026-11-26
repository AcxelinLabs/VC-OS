from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ReviewItemCreate(BaseModel):
    entity_id: UUID
    entity_type: str = Field(
        ...,
        pattern=r"^(startup|memo|communication|risk_flag|portfolio_alert)$",
    )
    action_type: str = Field(
        ...,
        pattern=r"^(advance_to_diligence|publish_memo|send_communication|"
        r"update_risk_classification|override_recommendation)$",
    )
    priority: int = Field(default=3, ge=1, le=5)
    title: str = Field(..., min_length=1, max_length=512)
    description: str = ""
    context_json: dict | None = None
    assigned_roles: list[str] = Field(default_factory=list, min_length=1)
    assigned_to: str | None = None
    requested_by: str = Field(..., min_length=1)
    expires_at: datetime | None = None


class ReviewItemRead(BaseModel):
    id: UUID
    tenant_id: str
    entity_id: UUID
    entity_type: str
    action_type: str
    status: str
    priority: int
    title: str
    description: str
    context_json: dict | None
    assigned_roles: list[str]
    assigned_to: str | None
    requested_by: str
    expires_at: datetime | None
    created_at: datetime
    updated_at: datetime | None

    model_config = {"from_attributes": True}


class QueueFilters(BaseModel):
    status: str | None = "pending"
    priority: int | None = None
    entity_type: str | None = None
    assigned_roles: list[str] | None = None
