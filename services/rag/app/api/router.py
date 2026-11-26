import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document_chunk import DocumentChunk
from app.schemas.rag import (
    ChunkWithCitation,
    Citation,
    ExplainedChunkScore,
    RetrieveExplainResponse,
    RetrieveRequest,
    RetrieveResponse,
)
from shared.auth.jwt_policy import TenantClass, tenant_class_of
from shared.auth.middleware import CurrentUser, get_current_user, require_roles
from shared.documents.types import UNDELETABLE_DOC_TYPES
from shared.observability.metrics import RAG_DELETES_REFUSED_TOTAL
from shared.db.session import get_tenant_db
from shared.llm.guard import BoundGuard
from shared.llm.guard.deps import get_guard, guard_http_error, is_model_failure

router = APIRouter(prefix="/v1")


def _get_rag_service(request: Request):
    """Dependency to get the RAGService from app state."""
    return request.app.state.rag_service


@router.post("/retrieve", response_model=RetrieveResponse)
async def retrieve(
    body: RetrieveRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    guard: Annotated[BoundGuard, Depends(get_guard)],
    rag_service=Depends(_get_rag_service),
) -> RetrieveResponse:
    """Retrieve the most relevant document chunks for a query.

    Performs hybrid (dense + sparse) retrieval with RRF fusion and LLM reranking.
    Results are scoped to the authenticated user's tenant. Embedding and reranking go
    through the AI guard (F02); a query with C4 data is refused (422).
    """
    try:
        return await rag_service.retrieve(
            query=body.query,
            tenant_id=user.tenant_id,
            top_k=body.top_k,
            doc_types=body.doc_types,
            sensitivity_levels=body.sensitivity_levels,
            db=db,
            llm=guard,
        )
    except Exception as exc:
        if is_model_failure(exc):
            raise guard_http_error(exc) from exc
        raise


@router.post("/retrieve/explain", response_model=RetrieveExplainResponse)
async def retrieve_explain(
    body: RetrieveRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    guard: Annotated[BoundGuard, Depends(get_guard)],
    rag_service=Depends(_get_rag_service),
) -> RetrieveExplainResponse:
    """Retrieve chunks with per-stage score breakdown for debugging/evaluation.

    Same as /retrieve but also returns dense, sparse, RRF, and rerank scores
    for each result chunk.
    """
    import time

    from app.core.retriever import rrf_fusion

    start_time = time.monotonic()

    # Run retrieval with intermediate score capture
    embedder = rag_service._embedder
    qdrant = rag_service._qdrant
    bm25 = rag_service._bm25
    reranker = rag_service._reranker

    query_vector = await embedder.embed_text(body.query, tenant_id=user.tenant_id)

    candidate_k = max(body.top_k * 3, 20)

    dense_results = await qdrant.search(
        query_vector=query_vector,
        tenant_id=user.tenant_id,
        top_k=candidate_k,
        doc_types=body.doc_types if body.doc_types else None,
        sensitivity_levels=body.sensitivity_levels if body.sensitivity_levels else None,
    )

    sparse_results = bm25.search(
        tenant_id=user.tenant_id,
        query=body.query,
        top_k=candidate_k,
    )

    fused = rrf_fusion(dense_results, sparse_results)
    top_fused = fused[: body.top_k * 2]

    dense_score_map = dict(dense_results)
    sparse_score_map = dict(sparse_results)
    rrf_score_map = dict(top_fused)

    chunk_ids = [cid for cid, _ in top_fused]

    chunk_uuids = []
    for cid in chunk_ids:
        try:
            chunk_uuids.append(uuid.UUID(cid))
        except ValueError:
            continue

    stmt = select(DocumentChunk).where(
        DocumentChunk.id.in_(chunk_uuids),
        DocumentChunk.tenant_id == user.tenant_id,
    )
    result = await db.execute(stmt)
    db_chunks = result.scalars().all()
    chunk_map = {str(c.id): c for c in db_chunks}

    rerank_input = [(cid, chunk_map[cid].text, rrf_score_map.get(cid, 0.0)) for cid in chunk_ids if cid in chunk_map]
    rerank = await reranker.rerank(query=body.query, chunks=rerank_input, top_k=body.top_k, llm=guard)
    reranked = rerank.ranked

    chunks_with_citations: list[ChunkWithCitation] = []
    score_details: list[ExplainedChunkScore] = []

    for chunk_id, rerank_score in reranked:
        chunk = chunk_map.get(chunk_id)
        if chunk is None:
            continue

        citation = Citation(
            chunk_id=str(chunk.id),
            document_id=str(chunk.document_id),
            source_ref=chunk.source_ref,
            doc_type=chunk.doc_type,
            page_number=chunk.page_number,
            slide_number=chunk.slide_number,
            text_preview=chunk.text[:150],
            relevance_score=rerank_score,
        )
        chunks_with_citations.append(ChunkWithCitation(text=chunk.text, citation=citation))

        score_details.append(
            ExplainedChunkScore(
                chunk_id=chunk_id,
                dense_score=dense_score_map.get(chunk_id),
                sparse_score=sparse_score_map.get(chunk_id),
                rrf_score=rrf_score_map.get(chunk_id, 0.0),
                rerank_score=rerank_score,
            )
        )

    elapsed_ms = (time.monotonic() - start_time) * 1000

    return RetrieveExplainResponse(
        query=body.query,
        chunks=chunks_with_citations,
        total_retrieved=len(chunks_with_citations),
        retrieval_time_ms=elapsed_ms,
        scores=score_details,
        rerank_status=rerank.status,
    )


# POST /v1/index was REMOVED on 2026-11-22 (F30-NR-23, F30-T12). It indexed caller-supplied,
# pre-parsed text with any doc_type, so it skipped ingestion's injection / hidden-text / PII scans
# and quarantine, in every tenant including startup workspaces. Text now reaches the index only
# through ingestion (upload → scans → vc.ingestion.raw → app/consumers/ingestion_consumer.py).


@router.get("/documents/{doc_id}/chunks")
async def list_document_chunks(
    doc_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
) -> list[dict]:
    """List all stored chunks for a document.

    Returns chunk metadata including text preview, chunk_type, and citation info.
    Scoped to the authenticated user's tenant.
    """
    try:
        doc_uuid = uuid.UUID(doc_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid document_id format",
        )

    stmt = (
        select(DocumentChunk)
        .where(
            DocumentChunk.document_id == doc_uuid,
            DocumentChunk.tenant_id == user.tenant_id,
        )
        .order_by(DocumentChunk.chunk_index)
    )
    result = await db.execute(stmt)
    chunks = result.scalars().all()

    return [
        {
            "id": str(c.id),
            "document_id": str(c.document_id),
            "chunk_index": c.chunk_index,
            "chunk_type": c.chunk_type,
            "doc_type": c.doc_type,
            "source_ref": c.source_ref,
            "page_number": c.page_number,
            "slide_number": c.slide_number,
            "sensitivity": c.sensitivity,
            "text_preview": c.text[:150],
            "superseded": c.superseded_at is not None,      # F30-T14: a newer version replaced it
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in chunks
    ]


@router.delete("/documents/{doc_id}", status_code=status.HTTP_200_OK)
async def delete_document(
    doc_id: str,
    user: Annotated[CurrentUser, Depends(require_roles("admin", "partner"))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    rag_service=Depends(_get_rag_service),
) -> dict:
    """Delete all indexed chunks for a document from Qdrant and Postgres.

    Requires admin or partner role of a VC workspace. Refused (F30-NR-20/22, owner decisions
    D7/D8 2026-11-22):
    * 403 for startup workspaces — their evaluated materials are add-only;
    * 409 for fund policy documents — policies are never deleted, only superseded.
    """
    if tenant_class_of(user.tenant_id) == TenantClass.STARTUP:
        RAG_DELETES_REFUSED_TOTAL.labels(reason="startup_workspace").inc()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Forbidden")
    try:
        doc_uuid = uuid.UUID(doc_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid document_id format",
        )
    protected = (await db.execute(select(DocumentChunk.id).where(
        DocumentChunk.document_id == doc_uuid, DocumentChunk.tenant_id == user.tenant_id,
        DocumentChunk.doc_type.in_(UNDELETABLE_DOC_TYPES)).limit(1))).first()
    if protected:
        RAG_DELETES_REFUSED_TOTAL.labels(reason="policy_document").inc()
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Fund policy documents cannot be deleted; publish a new version instead.")

    deleted_count = await rag_service.delete_document(
        document_id=doc_id,
        tenant_id=user.tenant_id,
        db=db,
    )

    return {
        "status": "deleted",
        "document_id": doc_id,
        "chunks_deleted": deleted_count,
    }
