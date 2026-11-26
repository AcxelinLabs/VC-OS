from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Connector schemas
# ---------------------------------------------------------------------------

class ConnectorCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=256)
    type: str = Field(
        ...,
        description="One of: file_upload, url, email, crm_export, google_drive",
    )
    config: dict[str, Any] = Field(default_factory=dict)


class ConnectorRead(BaseModel):
    id: uuid.UUID
    tenant_id: str           # tenant ids are strings ("fund-demo"); was uuid.UUID → 500 on list (fixed 2026-11-19)
    name: str
    type: str
    config_json: Optional[dict[str, Any]] = None
    status: str
    last_run_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Presign / upload schemas
# ---------------------------------------------------------------------------

class PresignRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=512)
    content_type: str = Field(default="application/octet-stream")


class PresignResponse(BaseModel):
    upload_url: str
    s3_key: str
    expires_in: int = 3600


class ConfirmUploadRequest(BaseModel):
    s3_key: str = Field(..., min_length=1)
    source_type: str = Field(..., description="e.g. file_upload, email, url")
    source_ref: str = Field(..., min_length=1)
    # F30-T14: this upload is a new version of that document (the caller's latest version)
    replaces_document_id: Optional[uuid.UUID] = None


class ConfirmUploadResponse(BaseModel):
    job_id: uuid.UUID
    document_id: Optional[uuid.UUID] = None
    status: str
    message: str
    # F02-T06: content-free reason codes when hidden text was found (e.g. "hidden_text:no_contrast")
    content_flags: list[str] = []
    version_number: Optional[int] = None
    previous_version_id: Optional[uuid.UUID] = None


class DocumentRead(BaseModel):
    """Content-free document metadata (F30-T14): no text, no storage key."""

    id: uuid.UUID
    file_name: str
    file_type: str
    doc_type: str
    status: str
    version_number: int
    version_root_id: Optional[uuid.UUID] = None
    previous_version_id: Optional[uuid.UUID] = None
    has_newer_version: bool = False
    created_at: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentRead]
    total: int
    page: int
    page_size: int
    # True for startup workspaces: documents are add-only (owner decision D7, F30-NR-21)
    add_only: bool


# ---------------------------------------------------------------------------
# Ingestion job schemas
# ---------------------------------------------------------------------------

class IngestionJobRead(BaseModel):
    id: uuid.UUID
    tenant_id: str           # tenant ids are strings ("fund-demo"); was uuid.UUID → 500 on list (fixed 2026-11-19)
    connector_id: Optional[uuid.UUID] = None
    document_id: Optional[uuid.UUID] = None
    status: str
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class IngestionJobListResponse(BaseModel):
    items: list[IngestionJobRead]
    total: int
    page: int
    page_size: int
