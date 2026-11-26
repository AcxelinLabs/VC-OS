"""F05 founder improvement memos (specs F05-NR-01…06; design v0.2).

Startup workspaces only (a VC firm gets 403). The context is ONLY the founder's own documents,
retrieved from RAG with the founder's own token (RLS + tenant filter); no VC service is called and no
VC data can enter (F05-R-02, product principle 6). Generation goes through the guard and the F19
gateway with task ``improvement_memo`` (routing rule startup-improvement-memo: founder admins).
The memo stays in the founder's workspace: it is never submitted for VC approval.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.jwt_policy import TenantClass, tenant_class_of
from shared.auth.middleware import CurrentUser, get_current_user, require_roles
from shared.db.session import get_tenant_db
from shared.llm.guard import BoundGuard
from shared.llm.guard.deps import caller_bearer_token, get_guard, guard_http_error, is_model_failure
from shared.utils.logging import get_logger

from app.core.improvement import ImprovementWriter
from app.core.quota_client import QuotaClient, QuotaRefused
from app.core.memo_orchestrator import RAG_URL, _request, rag_chunks_from
from app.models.memo import Memo
from app.models.memo_version import MemoVersion

logger = get_logger(__name__)
router = APIRouter(tags=["improvement-memos"])

RAG_TOP_K = 20
QUERY = ("pitch deck problem solution product market size business model traction revenue customers team "
         "competition go-to-market financials funding ask use of funds")
_writer = ImprovementWriter()
quota_client = QuotaClient()


def _startup_only(user: CurrentUser) -> None:
    if tenant_class_of(user.tenant_id) != TenantClass.STARTUP:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Improvement feedback is for startup workspaces.")


def founder_startup_id(tenant_id: str) -> uuid.UUID:
    """A founder workspace is one startup: a stable id derived from the workspace (memos.startup_id)."""
    return uuid.uuid5(uuid.NAMESPACE_URL, f"vcos:{tenant_id}")


async def founder_chunks(request: Request) -> list[dict]:
    """The founder's own document excerpts — RAG with the CALLER's token only."""
    headers = {"Authorization": f"Bearer {caller_bearer_token(request)}"}
    body, state = await _request("POST", f"{RAG_URL}/v1/retrieve", headers, "rag",
                                 {"query": QUERY, "top_k": RAG_TOP_K})
    if state != "ok":
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Your documents could not be read right now; nothing was generated. Please retry.")
    return rag_chunks_from(body or {})


def _response(memo: Memo) -> dict:
    return {"id": str(memo.id), "title": memo.title, "kind": memo.kind, "status": memo.status,
            "sections": memo.sections_json, "created_at": memo.created_at, "review_required": memo.review_required,
            "guard_flags": list(memo.guard_flags_json or []), "context_status": dict(memo.context_status_json or {}),
            "current_version": memo.current_version}


@router.post("/v1/improvement-memos", status_code=status.HTTP_201_CREATED)
async def generate_improvement_memo(
    request: Request,
    user: Annotated[CurrentUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    guard: Annotated[BoundGuard, Depends(get_guard)],
) -> dict:
    from shared.observability.metrics import IMPROVEMENT_MEMOS_TOTAL, IMPROVEMENT_SUGGESTIONS_DROPPED_TOTAL

    _startup_only(user)
    chunks = await founder_chunks(request)
    if not chunks:
        IMPROVEMENT_MEMOS_TOTAL.labels(outcome="no_evidence").inc()
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Upload your pitch deck or other documents first: feedback is based only on them.")
    # F06: one review is reserved BEFORE any model is asked; released unless a memo is stored
    token = caller_bearer_token(request)
    try:
        reservation = await quota_client.reserve(token)
    except QuotaRefused as exc:
        IMPROVEMENT_MEMOS_TOTAL.labels(outcome="quota_exhausted" if exc.status == 402 else "failed").inc()
        raise HTTPException(exc.status, exc.detail) from None
    try:
        sections, dropped = _writer.write(chunks, guard.for_purpose("improvement.memo"))
    except Exception as exc:
        await quota_client.finish(token, reservation, "release")
        await db.rollback()
        if is_model_failure(exc):
            from shared.llm.gateway import GatewayDenied

            IMPROVEMENT_MEMOS_TOTAL.labels(outcome="refused_policy" if isinstance(exc, GatewayDenied) else "failed").inc()
            raise guard_http_error(exc) from exc
        IMPROVEMENT_MEMOS_TOTAL.labels(outcome="failed").inc()
        raise
    if dropped:
        IMPROVEMENT_SUGGESTIONS_DROPPED_TOTAL.inc(dropped)
    memo = Memo(startup_id=founder_startup_id(user.tenant_id), tenant_id=user.tenant_id, kind="improvement",
                title=f"Improvement feedback — {datetime.now(tz=timezone.utc):%Y-%m-%d %H:%M} UTC", status="draft",
                sections_json=sections, generated_by=user.sub, current_version=1,
                review_required=guard.review_required,
                guard_flags_json=guard.codes() + ([f"improvement:points_dropped:{dropped}"] if dropped else []),
                context_status_json={"rag": "ok", "excerpts": len(chunks),
                                     "documents": len({c.get("document_id") for c in chunks})})
    try:
        db.add(memo)
        await db.flush()
        db.add(MemoVersion(memo_id=memo.id, tenant_id=user.tenant_id, version_number=1, sections_json=sections,
                           changed_by=user.sub, change_summary="Generated"))
        await db.flush()
        await db.refresh(memo)
    except Exception:
        await quota_client.finish(token, reservation, "release")
        raise
    await quota_client.finish(token, reservation, "commit")
    IMPROVEMENT_MEMOS_TOTAL.labels(outcome="generated").inc()
    logger.info("improvement_memo_generated", memo_id=str(memo.id), excerpts=len(chunks), dropped=dropped)
    return _response(memo)


@router.get("/v1/improvement-memos")
async def list_improvement_memos(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> list[dict]:
    _startup_only(user)
    rows = (await db.execute(select(Memo).where(Memo.tenant_id == user.tenant_id, Memo.kind == "improvement")
                             .order_by(Memo.created_at.desc()))).scalars().all()
    return [_response(m) for m in rows]
