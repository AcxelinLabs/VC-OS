from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class DecisionCreate(BaseModel):
    # Optional and ignored: the endpoint (/approve, /reject, /revise) is the decision. It was
    # required until 2026-11-19, so the frontend's approve/reject calls (comment only) got 422.
    decision: str | None = None
    comment: str | None = None
    override_reason: str | None = None


class DecisionRead(BaseModel):
    id: UUID
    tenant_id: str
    review_item_id: UUID
    entity_id: UUID
    decision: str
    decided_by: str
    comment: str | None
    override_reason: str | None
    decided_at: datetime
    created_at: datetime

    model_config = {"from_attributes": True}
