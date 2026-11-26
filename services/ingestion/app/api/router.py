"""FastAPI router for the Data Ingestion Platform."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.middleware import get_current_user, CurrentUser
from shared.db.session import get_tenant_db
from shared.utils.logging import get_logger

from app.core.antivirus import MalwareFound, ScanUnavailable
from app.core.ingestion_service import IngestionService, review_codes
from app.core.s3_client import S3Client, assert_key_owned_by
from app.models.connector import Connector
from app.models.ingestion_job import IngestionJob
from app.models.raw_document import RawDocument
from shared.auth.jwt_policy import TenantClass, tenant_class_of
from shared.documents.types import UNDELETABLE_DOC_TYPES
from app.schemas.ingestion import (
    ConnectorCreate,
    ConnectorRead,
    ConfirmUploadRequest,
    ConfirmUploadResponse,
    DocumentListResponse,
    DocumentRead,
    IngestionJobListResponse,
    IngestionJobRead,
    PresignRequest,
    PresignResponse,
)

logger = get_logger(__name__)
router = APIRouter()
_s3_client = S3Client()


# F04-NR-09 (owner decision 2026-11-23): what a startup workspace may upload.
STARTUP_UPLOAD_TYPES = (".pdf", ".pptx", ".docx", ".xlsx")
STARTUP_MAX_UPLOAD_BYTES = 25 * 1024 * 1024


def _is_startup(user: CurrentUser) -> bool:
    return tenant_class_of(user.tenant_id) == TenantClass.STARTUP


def _check_startup_type(filename: str) -> None:
    from shared.observability.metrics import UPLOADS_REFUSED_TOTAL

    if not filename.lower().endswith(STARTUP_UPLOAD_TYPES):
        UPLOADS_REFUSED_TOTAL.labels(reason="file_type").inc()
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                            "Upload a PDF, PowerPoint (.pptx), Word (.docx) or Excel (.xlsx) file.")


async def _check_startup_upload(body, user: CurrentUser, db: AsyncSession) -> None:
    """Startup workspaces: allowed type, consent to the current terms (F04-NR-07), ≤ 25 MB (NR-09)."""
    import asyncio

    from shared.observability.metrics import UPLOADS_REFUSED_TOTAL
    from app.core.consent import has_current_consent

    _check_startup_type(body.s3_key)
    if not await has_current_consent(db, user.tenant_id, user.sub):
        UPLOADS_REFUSED_TOTAL.labels(reason="no_consent").inc()
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Accept the current terms and data notice before uploading.")
    try:
        size = await asyncio.to_thread(_s3_client.object_size, body.s3_key)
    except Exception:  # noqa: BLE001 — the object is not there (or not readable): nothing to ingest
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The uploaded file was not found. Upload it again.") from None
    if size > STARTUP_MAX_UPLOAD_BYTES:
        UPLOADS_REFUSED_TOTAL.labels(reason="too_large").inc()
        await asyncio.to_thread(_s3_client.delete_object, body.s3_key, user.tenant_id)
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Files can be at most 25 MB.")


async def _replaceable(document_id: uuid.UUID, user: CurrentUser, db: AsyncSession) -> RawDocument:
    """The caller's document that a new upload may replace (F30-T14): it must exist in the caller's
    tenant (else 404, also for another tenant's id), be the LATEST version (409) and not be a fund
    policy (409; policies are versioned only through the policy route, F30-NR-06)."""
    doc = (await db.execute(select(RawDocument).where(
        RawDocument.id == document_id, RawDocument.tenant_id == user.tenant_id))).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    if doc.doc_type in UNDELETABLE_DOC_TYPES:
        raise HTTPException(status.HTTP_409_CONFLICT, "Fund policy documents are versioned on the Fund policies page.")
    successor = (await db.execute(select(RawDocument.id).where(
        RawDocument.previous_version_id == doc.id, RawDocument.tenant_id == user.tenant_id))).first()
    if successor:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "This document already has a newer version; upload the change as a version of the latest one.")
    return doc


def _document_read(doc: RawDocument, newer: set) -> DocumentRead:
    return DocumentRead(id=doc.id, file_name=doc.source_ref, file_type=doc.file_type, doc_type=doc.doc_type,
                        status=doc.status, version_number=doc.version_number, version_root_id=doc.version_root_id,
                        previous_version_id=doc.previous_version_id, has_newer_version=doc.id in newer,
                        created_at=doc.created_at)


# ---------------------------------------------------------------------------
# Connectors
# ---------------------------------------------------------------------------

@router.post(
    "/v1/connectors",
    response_model=ConnectorRead,
    status_code=status.HTTP_201_CREATED,
    tags=["connectors"],
)
async def create_connector(
    body: ConnectorCreate,
    db: AsyncSession = Depends(get_tenant_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> ConnectorRead:
    connector = Connector(
        tenant_id=current_user.tenant_id,
        name=body.name,
        type=body.type,
        config_json=body.config,
        status="active",
    )
    db.add(connector)
    await db.commit()
    await db.refresh(connector)
    logger.info("Connector created: id=%s tenant=%s", connector.id, current_user.tenant_id)
    return ConnectorRead.model_validate(connector)


@router.get(
    "/v1/connectors",
    response_model=list[ConnectorRead],
    tags=["connectors"],
)
async def list_connectors(
    db: AsyncSession = Depends(get_tenant_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> list[ConnectorRead]:
    stmt = select(Connector).where(Connector.tenant_id == current_user.tenant_id)
    result = await db.execute(stmt)
    connectors = result.scalars().all()
    return [ConnectorRead.model_validate(c) for c in connectors]


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------

@router.post(
    "/v1/upload/presign",
    response_model=PresignResponse,
    tags=["upload"],
)
async def presign_upload(
    body: PresignRequest,
    current_user: CurrentUser = Depends(get_current_user),
) -> PresignResponse:
    if _is_startup(current_user):
        _check_startup_type(body.filename)
    try:
        url, s3_key = _s3_client.generate_presigned_put(
            filename=body.filename,
            content_type=body.content_type,
            tenant_id=current_user.tenant_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename") from exc
    return PresignResponse(upload_url=url, s3_key=s3_key)


@router.post(
    "/v1/upload/confirm",
    response_model=ConfirmUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["upload"],
)
async def confirm_upload(
    body: ConfirmUploadRequest,
    db: AsyncSession = Depends(get_tenant_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> ConfirmUploadResponse:
    """
    Confirm that a file has been uploaded to S3 and trigger ingestion.
    Creates an IngestionJob and kicks off the ingestion pipeline.
    The key must belong to the caller's tenant (specs F01-T14, finding 5).
    """
    try:
        assert_key_owned_by(body.s3_key, current_user.tenant_id)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden") from exc
    if _is_startup(current_user):
        await _check_startup_upload(body, current_user, db)
    replaces = await _replaceable(body.replaces_document_id, current_user, db) if body.replaces_document_id else None

    job = IngestionJob(
        tenant_id=current_user.tenant_id,
        status="pending",
        started_at=datetime.now(tz=timezone.utc),
    )
    db.add(job)
    await db.flush()

    svc = IngestionService(db=db, s3_client=_s3_client)
    try:
        doc = await svc.ingest(
            job=job,
            s3_key=body.s3_key,
            source_type=body.source_type,
            source_ref=body.source_ref,
            tenant_id=current_user.tenant_id,
            replaces=replaces,
        )
        versions = {"version_number": doc.version_number, "previous_version_id": doc.previous_version_id}
        if replaces is not None and doc.previous_version_id != replaces.id:
            # identical content to a document that already exists: no new version was made
            return ConfirmUploadResponse(
                job_id=job.id, document_id=doc.id, status="skipped_duplicate", **versions,
                message="This file is identical to a document already in this workspace; no new version was created.")
        if doc.status == "quarantined":   # F02-T05: C4 data found — not indexed, admin notified
            return ConfirmUploadResponse(
                job_id=job.id,
                document_id=doc.id,
                status="quarantined",
                **versions,
                message="The document contains sensitive personal or financial data (e.g. ID, card or health "
                        "numbers). It was quarantined: it is not searchable and was not sent to any AI model. "
                        "An administrator has been asked to review it.",
            )
        flags = doc.content_flags_json or None
        if flags:   # F02-T06: hidden text found — handled, and the document was sent for review
            removed = flags.get("hidden_text_removed", True)
            return ConfirmUploadResponse(
                job_id=job.id,
                document_id=doc.id,
                status="completed",
                message=("Ingestion completed. The document contains text a reader cannot see (e.g. white or "
                         "tiny text). " + ("It was removed before search and AI analysis. " if removed else
                         "Hidden spreadsheet content was kept because it may be real data. ")
                         + "The document was sent for human review."),
                content_flags=review_codes(flags),
                **versions,
            )
        return ConfirmUploadResponse(
            job_id=job.id,
            document_id=doc.id,
            status="completed",
            message="Ingestion completed successfully." if replaces is None
            else f"Version {doc.version_number} was stored and indexed; earlier versions are kept.",
            **versions,
        )
    except MalwareFound:
        # owner decision 2026-11-23: every upload is virus-scanned; the file was deleted, nothing stored
        return ConfirmUploadResponse(
            job_id=job.id, document_id=None, status="rejected_malware",
            message="The virus scan found malware in this file. It was deleted; nothing was stored or analysed.")
    except ScanUnavailable as exc:
        return ConfirmUploadResponse(
            job_id=job.id, document_id=None, status="scan_unavailable",
            message=("The file is larger than the virus scanner accepts (100 MB); nothing was stored."
                     if exc.reason == "size_limit" else
                     "Virus scanning is unavailable right now, so the file was not accepted; nothing was "
                     "stored. Try again in a few minutes."))
    except Exception as exc:
        logger.error("ingestion_failed", job_id=str(job.id), error_type=type(exc).__name__)
        # No exception text in the response or log (it can carry internal details or content);
        # the job row records the failure (fixed 2026-11-19).
        return ConfirmUploadResponse(
            job_id=job.id,
            document_id=None,
            status="failed",
            message="The document could not be processed; nothing was indexed.",
        )


# ---------------------------------------------------------------------------
# Connector trigger
# ---------------------------------------------------------------------------

@router.post(
    "/v1/ingest/trigger/{conn_id}",
    response_model=IngestionJobRead,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["ingestion"],
)
async def trigger_connector_ingestion(
    conn_id: uuid.UUID,
    db: AsyncSession = Depends(get_tenant_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> IngestionJobRead:
    """Manually trigger ingestion for a connector."""
    stmt = select(Connector).where(
        Connector.id == conn_id,
        Connector.tenant_id == current_user.tenant_id,
    )
    result = await db.execute(stmt)
    connector = result.scalar_one_or_none()

    if connector is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Connector {conn_id} not found.",
        )
    if connector.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Connector {conn_id} is not active (status={connector.status}).",
        )

    job = IngestionJob(
        tenant_id=current_user.tenant_id,
        connector_id=connector.id,
        status="pending",
        started_at=datetime.now(tz=timezone.utc),
    )
    db.add(job)

    # Update connector last_run_at
    connector.last_run_at = datetime.now(tz=timezone.utc)
    await db.commit()
    await db.refresh(job)

    logger.info(
        "Connector ingestion triggered: connector_id=%s job_id=%s",
        conn_id,
        job.id,
    )
    return IngestionJobRead.model_validate(job)


# ---------------------------------------------------------------------------
# Ingestion jobs
# ---------------------------------------------------------------------------

@router.get(
    "/v1/ingestion/jobs",
    response_model=IngestionJobListResponse,
    tags=["jobs"],
)
async def list_jobs(
    status_filter: Optional[str] = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_tenant_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> IngestionJobListResponse:
    base_stmt = select(IngestionJob).where(
        IngestionJob.tenant_id == current_user.tenant_id
    )
    if status_filter:
        base_stmt = base_stmt.where(IngestionJob.status == status_filter)

    count_stmt = select(func.count()).select_from(base_stmt.subquery())
    total_result = await db.execute(count_stmt)
    total = total_result.scalar_one()

    offset = (page - 1) * page_size
    page_stmt = (
        base_stmt.order_by(IngestionJob.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    page_result = await db.execute(page_stmt)
    jobs = page_result.scalars().all()

    return IngestionJobListResponse(
        items=[IngestionJobRead.model_validate(j) for j in jobs],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/v1/ingestion/jobs/{job_id}",
    response_model=IngestionJobRead,
    tags=["jobs"],
)
async def get_job(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_tenant_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> IngestionJobRead:
    stmt = select(IngestionJob).where(
        IngestionJob.id == job_id,
        IngestionJob.tenant_id == current_user.tenant_id,
    )
    result = await db.execute(stmt)
    job = result.scalar_one_or_none()

    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found.",
        )
    return IngestionJobRead.model_validate(job)


# ---------------------------------------------------------------------------
# Documents and versions (F30-T14) — metadata only: no text, no storage keys
# ---------------------------------------------------------------------------

@router.get("/v1/documents", response_model=DocumentListResponse, tags=["documents"])
async def list_documents(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_tenant_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> DocumentListResponse:
    """The workspace's documents, LATEST version of each (earlier versions: ``/versions``)."""
    successor = select(RawDocument.previous_version_id).where(
        RawDocument.tenant_id == current_user.tenant_id, RawDocument.previous_version_id.is_not(None))
    base = select(RawDocument).where(RawDocument.tenant_id == current_user.tenant_id,
                                     RawDocument.id.not_in(successor))
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    docs = (await db.execute(base.order_by(RawDocument.created_at.desc())
                             .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return DocumentListResponse(items=[_document_read(d, set()) for d in docs], total=total, page=page,
                                page_size=page_size,
                                add_only=tenant_class_of(current_user.tenant_id) == TenantClass.STARTUP)


@router.get("/v1/documents/{document_id}/versions", response_model=list[DocumentRead], tags=["documents"])
async def list_versions(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_tenant_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> list[DocumentRead]:
    """Every version of the document's family, newest first (404 for another tenant's id)."""
    doc = (await db.execute(select(RawDocument).where(
        RawDocument.id == document_id, RawDocument.tenant_id == current_user.tenant_id))).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    root = doc.version_root_id or doc.id
    family = (await db.execute(select(RawDocument).where(
        RawDocument.tenant_id == current_user.tenant_id,
        (RawDocument.id == root) | (RawDocument.version_root_id == root))
        .order_by(RawDocument.version_number.desc()))).scalars().all()
    newer = {d.previous_version_id for d in family if d.previous_version_id}
    return [_document_read(d, newer) for d in family]
