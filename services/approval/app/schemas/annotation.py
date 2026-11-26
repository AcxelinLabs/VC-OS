from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class AnnotationCreate(BaseModel):
    content: str = Field(..., min_length=1)
    annotation_type: str = Field(default="comment", pattern=r"^(comment|edit|suggestion)$")


class AnnotationRead(BaseModel):
    id: UUID
    tenant_id: str
    review_item_id: UUID
    author_id: str
    content: str
    annotation_type: str
    created_at: datetime

    model_config = {"from_attributes": True}
