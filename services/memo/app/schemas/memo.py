"""Pydantic schemas for the memo service API."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class GenerateMemoRequest(BaseModel):
    """Request body for generating a new investment memo."""

    startup_id: str
    startup_name: str
    template_type: str = "full_memo"


class MemoSectionResponse(BaseModel):
    """A single memo section with its citations."""

    name: str
    content: str
    citations: list[dict[str, Any]] = Field(default_factory=list)


class MemoResponse(BaseModel):
    kind: str = "investment"      # F05: "improvement" = founder feedback memo (startup workspace)
    """Response body for a memo."""

    id: str
    startup_id: str
    title: str
    status: str
    sections: dict[str, Any]
    recommendation: str | None = None
    composite_score: float | None = None
    current_version: int
    created_at: datetime
    # F02: guard review state, content-free codes, and context source availability
    review_required: bool = False
    guard_flags: list[str] = []
    context_status: dict[str, str] = {}
    # F07 approval lifecycle (subjects are user ids; reason = reviewer's comment on return to draft)
    submitted_version: int | None = None
    submitted_by: str | None = None
    submitted_at: datetime | None = None
    approved_version: int | None = None
    approved_by: str | None = None
    approved_at: datetime | None = None
    last_decision: str | None = None
    last_decision_by: str | None = None
    last_decision_at: datetime | None = None
    last_decision_reason: str | None = None

    model_config = {"from_attributes": True}


class MemoVersionResponse(BaseModel):
    """Response body for a memo version entry."""

    version_number: int
    changed_by: str
    change_summary: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class UpdateSectionRequest(BaseModel):
    """Request body for updating a specific section of a memo."""

    section_name: str
    content: str


class ExportRequest(BaseModel):
    """Request body for exporting a memo (F07-NR-07): json, md or pdf; optionally a saved version."""

    format: Literal["json", "md", "pdf"] = "json"
    version: int | None = Field(default=None, ge=1)


class CreateTemplateRequest(BaseModel):
    """Request body for creating a custom memo template."""

    name: str
    template_type: str
    sections_config: list[dict[str, Any]]
    is_default: bool = False


class TemplateResponse(BaseModel):
    """Response body for a memo template."""

    id: str
    name: str
    template_type: str
    sections_config: list[dict[str, Any]]
    is_default: bool
    created_at: datetime

    model_config = {"from_attributes": True}
