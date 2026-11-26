"""API router for the memo service."""
from __future__ import annotations

import asyncio
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.middleware import CurrentUser, get_current_user, require_roles
from shared.db.session import get_tenant_db
from shared.events.schemas import ApprovalRequestedEvent
from shared.events.topics import KafkaTopic
from shared.llm.guard import BoundGuard
from shared.llm.guard.deps import caller_bearer_token, get_guard, guard_http_error, is_model_failure
from shared.utils.logging import get_logger

from app.core import approval_state, export as memo_export
from app.core.memo_orchestrator import EvidenceUnavailable, MemoOrchestrator
from app.core.template_manager import TemplateManager
from app.models.memo import Memo
from app.models.memo_template import MemoTemplate
from app.models.memo_version import MemoVersion
from app.schemas.memo import (
    CreateTemplateRequest,
    ExportRequest,
    GenerateMemoRequest,
    MemoResponse,
    MemoVersionResponse,
    TemplateResponse,
    UpdateSectionRequest,
)

logger = get_logger(__name__)
router = APIRouter()

_orchestrator = MemoOrchestrator()
_template_manager = TemplateManager()

# Who may write memos and move them through the lifecycle (F07): analysts, partners, admins.
_AUTHORS = ("analyst", "partner", "admin")


def _memo_to_response(memo: Memo) -> MemoResponse:
    """Convert a Memo ORM object to a MemoResponse schema."""
    return MemoResponse(
        kind=memo.kind or "investment",
        id=str(memo.id),
        startup_id=str(memo.startup_id),
        title=memo.title,
        status=memo.status,
        sections=memo.sections_json,
        recommendation=memo.recommendation,
        composite_score=memo.composite_score,
        current_version=memo.current_version,
        created_at=memo.created_at,
        review_required=memo.review_required,
        guard_flags=list(memo.guard_flags_json or []),
        context_status=dict(memo.context_status_json or {}),
        submitted_version=memo.submitted_version,
        submitted_by=memo.submitted_by,
        submitted_at=memo.submitted_at,
        approved_version=memo.approved_version,
        approved_by=memo.approved_by,
        approved_at=memo.approved_at,
        last_decision=memo.last_decision,
        last_decision_by=memo.last_decision_by,
        last_decision_at=memo.last_decision_at,
        last_decision_reason=memo.last_decision_reason,
    )


async def _load_memo(memo_id: str, user: CurrentUser, db: AsyncSession, *, for_update: bool = False) -> Memo:
    """The caller's tenant's memo, or 404 (also for a malformed id or another tenant's memo, F07-NR-08)."""
    try:
        key = uuid.UUID(memo_id)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Memo {memo_id} not found") from None
    stmt = select(Memo).where(Memo.id == key, Memo.tenant_id == user.tenant_id)
    if for_update:
        stmt = stmt.with_for_update()
    memo = (await db.execute(stmt)).scalar_one_or_none()
    if memo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Memo {memo_id} not found")
    return memo


def _conflict(exc: approval_state.TransitionError) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(exc))


def _publisher():
    from shared.events.producer import kafka_producer

    return kafka_producer.publish


# ---- Memo endpoints --------------------------------------------------------


@router.post(
    "/v1/memos",
    status_code=status.HTTP_201_CREATED,
    tags=["memos"],
)
async def generate_memo(
    body: GenerateMemoRequest,
    request: Request,
    user: Annotated[CurrentUser, Depends(require_roles("analyst"))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    guard: Annotated[BoundGuard, Depends(get_guard)],
) -> MemoResponse:
    """Generate a new investment memo for a startup.

    Context is fetched with the CALLER's token (F02-NR-10); every section goes through the AI
    guard and the grounding check (F02-NR-05). Without RAG evidence, or if a model call fails,
    nothing is stored.
    """
    template = _template_manager.get_default_template(body.template_type)
    try:
        memo = await _orchestrator.generate_memo(
            startup_id=body.startup_id,
            startup_name=body.startup_name,
            tenant_id=user.tenant_id,
            auth_token=caller_bearer_token(request),
            db=db,
            llm=guard,
            template=template,
            created_by=user.sub,
        )
    except EvidenceUnavailable as exc:
        await db.rollback()
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "No document evidence could be retrieved for this startup; no memo was generated.") from exc
    except Exception as exc:
        await db.rollback()
        if is_model_failure(exc):
            raise guard_http_error(exc) from exc
        raise
    return _memo_to_response(memo)


@router.get("/v1/memos/{memo_id}", tags=["memos"])
async def get_memo(
    memo_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> MemoResponse:
    """Get a memo by ID with all sections, citations and its approval state."""
    return _memo_to_response(await _load_memo(memo_id, user, db))


@router.put("/v1/memos/{memo_id}", tags=["memos"])
async def update_memo_section(
    memo_id: str,
    body: UpdateSectionRequest,
    user: Annotated[CurrentUser, Depends(require_roles("analyst"))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> MemoResponse:
    """Update a single section of a DRAFT memo. Creates a new version.

    409 while the memo waits for approval or after it was approved (F07-NR-06, TC-GAP-D2-05).
    """
    memo = await _load_memo(memo_id, user, db, for_update=True)
    try:
        approval_state.assert_editable(memo)
    except approval_state.TransitionError as exc:
        raise _conflict(exc) from None

    sections = dict(memo.sections_json)
    previous = sections.get(body.section_name)
    previous = previous if isinstance(previous, dict) else {}
    # keep the section's citations and unsupported-statement list (the UI and exports rely on both)
    sections[body.section_name] = {**previous, "content": body.content,
                                   "citations": previous.get("citations", []),
                                   "unsupported": previous.get("unsupported", [])}
    memo.sections_json = sections
    memo.current_version += 1

    db.add(MemoVersion(
        memo_id=memo.id,
        tenant_id=user.tenant_id,
        version_number=memo.current_version,
        sections_json=sections,
        changed_by=user.sub,
        change_summary=f"Updated section: {body.section_name}",
    ))
    await db.flush()
    return _memo_to_response(memo)


@router.post("/v1/memos/{memo_id}/submit", tags=["memos"])
async def submit_memo(
    memo_id: str,
    user: Annotated[CurrentUser, Depends(require_roles(*_AUTHORS))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> MemoResponse:
    """Submit the current draft version for approval (F07-NR-02, TC-GAP-D2-01).

    The change is flushed first (database errors surface before anything is sent), then the
    approval request is published BEFORE the commit: if it cannot be published the request fails
    with 503 and the memo stays a draft (no memo waits for an item that never exists).
    """
    from shared.observability.metrics import MEMO_APPROVAL_TRANSITIONS_TOTAL

    memo = await _load_memo(memo_id, user, db, for_update=True)
    try:
        approval_state.submit(memo, user_sub=user.sub)
    except approval_state.TransitionError as exc:
        raise _conflict(exc) from None
    await db.flush()
    event = ApprovalRequestedEvent(
        tenant_id=user.tenant_id, entity_type="memo", entity_id=memo.id, action_type="publish_memo",
        entity_version=memo.current_version, title=memo.title[:300], requested_by=user.sub,
        review_required=bool(memo.review_required), codes=[str(c) for c in (memo.guard_flags_json or [])][:50],
    )
    key = str(memo.id)                       # read before a rollback expires the object
    try:
        await asyncio.to_thread(_publisher(), KafkaTopic.APPROVAL_REQUESTED, event, key)
    except Exception as exc:  # noqa: BLE001
        await db.rollback()
        logger.error("memo_approval_request_publish_failed", memo_id=key, error_type=type(exc).__name__)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "The approval request could not be sent; the memo is still a draft. Please retry.") from None
    MEMO_APPROVAL_TRANSITIONS_TOTAL.labels(transition="submitted").inc()
    logger.info("memo_submitted", memo_id=str(memo.id), version=memo.current_version)
    return _memo_to_response(memo)


@router.post("/v1/memos/{memo_id}/new-draft", tags=["memos"])
async def start_new_draft(
    memo_id: str,
    user: Annotated[CurrentUser, Depends(require_roles(*_AUTHORS))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> MemoResponse:
    """Start a new draft (version + 1) from an approved memo (F07-NR-06). The approved version stays
    in the version history and remains exportable."""
    from shared.observability.metrics import MEMO_APPROVAL_TRANSITIONS_TOTAL

    memo = await _load_memo(memo_id, user, db, for_update=True)
    approved = memo.approved_version
    try:
        version = approval_state.start_new_draft(memo)
    except approval_state.TransitionError as exc:
        raise _conflict(exc) from None
    db.add(MemoVersion(
        memo_id=memo.id, tenant_id=user.tenant_id, version_number=version, sections_json=dict(memo.sections_json),
        changed_by=user.sub, change_summary=f"New draft from approved version {approved}",
    ))
    await db.flush()
    MEMO_APPROVAL_TRANSITIONS_TOTAL.labels(transition="new_draft").inc()
    return _memo_to_response(memo)


@router.get("/v1/memos/{memo_id}/versions", tags=["memos"])
async def get_memo_versions(
    memo_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> list[MemoVersionResponse]:
    """Get version history for a memo."""
    memo = await _load_memo(memo_id, user, db)
    stmt = (
        select(MemoVersion)
        .where(
            MemoVersion.memo_id == memo.id,
            MemoVersion.tenant_id == user.tenant_id,
        )
        .order_by(MemoVersion.version_number.desc())
    )
    versions = (await db.execute(stmt)).scalars().all()
    return [
        MemoVersionResponse(
            version_number=v.version_number,
            changed_by=v.changed_by,
            change_summary=v.change_summary,
            created_at=v.created_at,
        )
        for v in versions
    ]


_MEDIA = {"md": "text/markdown; charset=utf-8", "pdf": "application/pdf"}


async def _export(memo_id: str, fmt: str, version: int | None, user: CurrentUser, db: AsyncSession):
    """Shared by GET and POST export (F07-NR-07/08). Tenant check via ``_load_memo`` (404)."""
    from shared.observability.metrics import MEMO_EXPORTS_TOTAL

    memo = await _load_memo(memo_id, user, db)
    sections, number = memo.sections_json, memo.current_version
    if version is not None and version != memo.current_version:
        snapshot = (await db.execute(select(MemoVersion).where(
            MemoVersion.memo_id == memo.id, MemoVersion.tenant_id == user.tenant_id,
            MemoVersion.version_number == version))).scalar_one_or_none()
        if snapshot is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Version {version} of this memo not found")
        sections, number = snapshot.sections_json, version
    if fmt == "json":
        MEMO_EXPORTS_TOTAL.labels(format="json", outcome="ok").inc()
        payload = _memo_to_response(memo).model_dump(mode="json")
        payload["sections"], payload["exported_version"] = sections, number
        return {"format": "json", "memo": payload}

    view = memo_export.ExportView(
        memo_id=str(memo.id), title=memo.title, tenant_id=user.tenant_id, version=number,
        status_line=memo_export.status_line(memo, number), sections=sections,
        recommendation=memo.recommendation, composite_score=memo.composite_score,
        review_required=bool(memo.review_required), guard_flags=[str(c) for c in (memo.guard_flags_json or [])],
    )
    try:
        body = await asyncio.to_thread(memo_export.render, view, fmt)
    except memo_export.ExportFailed:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "The export could not be created.") from None
    logger.info("memo_exported", memo_id=str(memo.id), format=fmt, version=number, size=len(body))
    return Response(content=body, media_type=_MEDIA[fmt], headers={
        "Content-Disposition": f'attachment; filename="{memo_export.filename(view, fmt)}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store",
    })


@router.get("/v1/memos/{memo_id}/export", tags=["memos"])
async def export_memo_file(
    memo_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    format: Literal["md", "pdf", "json"] = Query(default="md"),
    version: int | None = Query(default=None, ge=1),
):
    """Download the memo (or a saved version) as Markdown, PDF or JSON, with its citations, approval
    status and a confidentiality footer."""
    return await _export(memo_id, format, version, user, db)


@router.post("/v1/memos/{memo_id}/export", tags=["memos"])
async def export_memo(
    memo_id: str,
    body: ExportRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    """Export a memo in the requested format (kept for existing callers; same as the GET route)."""
    return await _export(memo_id, body.format, body.version, user, db)


@router.get("/v1/memos", tags=["memos"])
async def list_memos(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    startup_id: str | None = Query(default=None),
) -> list[MemoResponse]:
    """List memos, optionally filtered by startup_id."""
    stmt = select(Memo).where(Memo.tenant_id == user.tenant_id)
    if startup_id:
        try:
            stmt = stmt.where(Memo.startup_id == uuid.UUID(startup_id))
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "startup_id must be a UUID") from None
    stmt = stmt.order_by(Memo.created_at.desc())

    result = await db.execute(stmt)
    memos = result.scalars().all()
    return [_memo_to_response(m) for m in memos]


# ---- Template endpoints -----------------------------------------------------


@router.post(
    "/v1/templates",
    status_code=status.HTTP_201_CREATED,
    tags=["templates"],
)
async def create_template(
    body: CreateTemplateRequest,
    user: Annotated[CurrentUser, Depends(require_roles("admin", "partner"))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> TemplateResponse:
    """Create a custom memo template."""
    template = MemoTemplate(
        tenant_id=user.tenant_id,
        name=body.name,
        template_type=body.template_type,
        sections_config=body.sections_config,
        is_default=body.is_default,
    )
    db.add(template)
    await db.flush()
    await db.refresh(template)

    return TemplateResponse(
        id=str(template.id),
        name=template.name,
        template_type=template.template_type,
        sections_config=template.sections_config,
        is_default=template.is_default,
        created_at=template.created_at,
    )


@router.get("/v1/templates", tags=["templates"])
async def list_templates(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> list[dict[str, Any]]:
    """List all available memo templates (built-in)."""
    return _template_manager.list_templates()
