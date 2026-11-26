import time
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.bm25_index import BM25Index
from app.core.chunkers.paragraph_chunker import ParagraphChunker
from app.core.chunkers.section_chunker import SectionChunker
from app.core.chunkers.slide_chunker import SlideChunker
from app.core.chunkers.table_chunker import TableChunker
from app.core.citation_builder import CitationBuilder
from app.core.embedder import Embedder
from app.core.qdrant_store import QdrantStore
from app.core.reranker import Reranker
from app.core.retriever import Retriever
from app.models.document_chunk import DocumentChunk
from app.schemas.rag import ChunkWithCitation
from app.schemas.rag import Citation as CitationSchema
from app.schemas.rag import RetrieveResponse
from shared.documents.types import DocType, normalize_doc_type
from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger

logger = get_logger(__name__)

# Keyed by the shared DocType vocabulary (F27-T02). Previously keyed "financial",
# which ingestion never produced ("financial_model"), so spreadsheets got paragraphs.
_CHUNKER_MAP = {
    DocType.PITCH_DECK: SlideChunker,
    DocType.FINANCIAL_MODEL: TableChunker,
    DocType.LEGAL: SectionChunker,
    DocType.MEMO: SectionChunker,
    DocType.REPORT: SectionChunker,
}

# Chunkers that need structured input, and the parsed_content key holding it.
_STRUCTURED_INPUT = {SlideChunker: "slides", TableChunker: "tables"}


def select_chunking(doc_type: object, parsed_content: dict):
    """Return (chunker, content) for a document.

    A structured chunker is used only when its structure is present. Before
    F27-T02 a pitch deck or financial model without slides/tables handed the raw
    text *string* to the slide/table chunker, which iterated it character by
    character; now it falls back to the paragraph chunker.
    """
    chunker_cls = _CHUNKER_MAP.get(normalize_doc_type(doc_type), ParagraphChunker)
    key = _STRUCTURED_INPUT.get(chunker_cls)
    if key is not None:
        structured = parsed_content.get(key)
        if isinstance(structured, list) and structured:
            return chunker_cls(), structured
        chunker_cls = ParagraphChunker
    return chunker_cls(), parsed_content.get("text", "") or ""


class RAGService:
    """Orchestrates document indexing and RAG retrieval."""

    def __init__(
        self,
        qdrant: QdrantStore,
        bm25: BM25Index,
        embedder: Embedder,
        reranker: Reranker,
    ) -> None:
        self._qdrant = qdrant
        self._bm25 = bm25
        self._embedder = embedder
        self._reranker = reranker
        self._retriever = Retriever(qdrant=qdrant, bm25=bm25, embedder=embedder)
        self._citation_builder = CitationBuilder()

    def _get_chunker(self, doc_type: str):
        """Return the chunker for a doc_type assuming its structure is present."""
        return _CHUNKER_MAP.get(normalize_doc_type(doc_type), ParagraphChunker)()

    async def index_document(
        self,
        document_id: str,
        tenant_id: str,
        doc_type: str,
        source_ref: str,
        parsed_content: dict,
        db: AsyncSession,
    ) -> list[DocumentChunk]:
        """Index a document by chunking, embedding, and storing in Postgres + Qdrant + BM25.

        Pipeline:
            1. Select chunker based on doc_type.
            2. Chunk the content.
            3. Embed all chunks in batch.
            4. Persist DocumentChunk records to Postgres.
            5. Upsert vectors to Qdrant.
            6. Add chunks to in-memory BM25 index.

        Args:
            document_id: UUID string of the document.
            tenant_id: Tenant owning the document.
            doc_type: Document type hint for chunker selection.
            source_ref: Original document reference (URL, S3 key, etc.).
            parsed_content: Dict with keys text, slides, and/or tables.
            db: Async SQLAlchemy session.

        Returns:
            List of persisted DocumentChunk ORM objects.
        """
        chunker, content = select_chunking(doc_type, parsed_content)
        doc_type = str(normalize_doc_type(doc_type))

        chunk_results = chunker.chunk(content, doc_type=doc_type)

        if not chunk_results:
            logger.warning(
                "rag_service_no_chunks",
                document_id=document_id,
                doc_type=doc_type,
            )
            return []

        texts = [cr.text for cr in chunk_results]
        vectors = await self._embedder.embed_batch(texts, tenant_id=tenant_id)

        doc_uuid = uuid.UUID(document_id)
        sensitivity = parsed_content.get("sensitivity", "confidential")

        db_chunks: list[DocumentChunk] = []
        for i, (cr, vector) in enumerate(zip(chunk_results, vectors)):
            point_id = str(uuid.uuid4())
            metadata = cr.metadata

            chunk = DocumentChunk(
                tenant_id=tenant_id,
                document_id=doc_uuid,
                chunk_index=cr.chunk_index,
                chunk_type=cr.chunk_type,
                text=cr.text,
                metadata_json=metadata,
                qdrant_point_id=point_id,
                doc_type=doc_type,
                source_ref=source_ref,
                page_number=metadata.get("page_number"),
                slide_number=metadata.get("slide_number"),
                sensitivity=sensitivity,
            )
            db.add(chunk)
            db_chunks.append(chunk)

        await db.flush()  # assigns IDs without committing

        # Upsert to Qdrant
        await self._qdrant.upsert_chunks(chunks=db_chunks, vectors=vectors)

        # Update BM25 index
        bm25_entries = [(str(chunk.id), chunk.text) for chunk in db_chunks]
        self._bm25.add_chunks(tenant_id=tenant_id, new_chunks=bm25_entries)

        logger.info(
            "rag_service_indexed",
            document_id=document_id,
            tenant_id=tenant_id,
            chunks=len(db_chunks),
        )

        return db_chunks

    async def retrieve(
        self,
        query: str,
        tenant_id: str,
        top_k: int,
        doc_types: list[str],
        sensitivity_levels: list[str],
        db: AsyncSession,
        llm: BoundGuard,
    ) -> RetrieveResponse:
        """Execute a full RAG retrieval pipeline and return annotated results.

        Pipeline:
            1. Hybrid retrieval (dense + sparse, RRF fusion) via Retriever.
            2. Load DocumentChunk records from Postgres by the returned IDs.
            3. Rerank via LLM Reranker.
            4. Build Citations for each result.
            5. Return a RetrieveResponse with timing metadata.

        Args:
            query: User query string.
            tenant_id: Tenant scope.
            top_k: Number of results to return.
            doc_types: Filter by document types (empty = no filter).
            sensitivity_levels: Filter by sensitivity (e.g. ["public", "confidential"]).
            db: Async SQLAlchemy session.

        Returns:
            RetrieveResponse with annotated chunks and timing information.
        """
        start_time = time.monotonic()

        # Step 1: Retrieve chunk IDs
        retrieved = await self._retriever.retrieve(
            query=query,
            tenant_id=tenant_id,
            top_k=top_k * 2,  # over-fetch for reranking
            # Normalise filter values to the shared vocabulary (legacy "financial" → "financial_model").
            doc_types=[str(normalize_doc_type(t)) for t in doc_types] if doc_types else None,
            sensitivity_levels=sensitivity_levels if sensitivity_levels else None,
        )

        if not retrieved:
            elapsed_ms = (time.monotonic() - start_time) * 1000
            return RetrieveResponse(
                query=query,
                chunks=[],
                total_retrieved=0,
                retrieval_time_ms=elapsed_ms,
                rerank_status="not_needed",
            )

        chunk_id_to_rrf_score = {chunk_id: score for chunk_id, score in retrieved}
        chunk_ids = list(chunk_id_to_rrf_score.keys())

        # Step 2: Fetch DocumentChunk records from Postgres
        chunk_uuids = []
        for cid in chunk_ids:
            try:
                chunk_uuids.append(uuid.UUID(cid))
            except ValueError:
                continue

        stmt = select(DocumentChunk).where(
            DocumentChunk.id.in_(chunk_uuids),
            DocumentChunk.tenant_id == tenant_id,
            DocumentChunk.superseded_at.is_(None),       # F30-T14: only the latest version of a document
        )
        result = await db.execute(stmt)
        db_chunks = result.scalars().all()

        # Build a map by ID string
        chunk_map: dict[str, DocumentChunk] = {str(c.id): c for c in db_chunks}

        # Step 3: Rerank
        rerank_input = [
            (cid, chunk_map[cid].text, chunk_id_to_rrf_score[cid])
            for cid in chunk_ids
            if cid in chunk_map
        ]
        rerank = await self._reranker.rerank(query=query, chunks=rerank_input, top_k=top_k, llm=llm)
        reranked = rerank.ranked

        # Step 4: Build citations
        chunks_with_citations: list[ChunkWithCitation] = []
        for chunk_id, score in reranked:
            chunk = chunk_map.get(chunk_id)
            if chunk is None:
                continue

            citation_obj = self._citation_builder.build(chunk=chunk, relevance_score=score)

            citation_schema = CitationSchema(
                chunk_id=citation_obj.chunk_id,
                document_id=citation_obj.document_id,
                source_ref=citation_obj.source_ref,
                doc_type=citation_obj.doc_type,
                page_number=citation_obj.page_number,
                slide_number=citation_obj.slide_number,
                text_preview=citation_obj.text_preview,
                relevance_score=citation_obj.relevance_score,
            )

            chunks_with_citations.append(
                ChunkWithCitation(
                    text=chunk.text,
                    citation=citation_schema,
                )
            )

        elapsed_ms = (time.monotonic() - start_time) * 1000

        return RetrieveResponse(
            query=query,
            chunks=chunks_with_citations,
            total_retrieved=len(chunks_with_citations),
            retrieval_time_ms=elapsed_ms,
            rerank_status=rerank.status,
        )

    async def supersede_document(self, document_id: str, tenant_id: str, db: AsyncSession) -> int:
        """F30-T14: a newer version of ``document_id`` was indexed. Its chunks are KEPT (every
        version stays readable, citations stay valid) but marked superseded in Postgres and Qdrant
        and removed from the in-memory keyword index, so retrieval returns only the latest version.
        Idempotent. Returns the number of chunks newly marked."""
        from sqlalchemy import func, update

        from shared.observability.metrics import DOCUMENT_VERSIONS_SUPERSEDED_TOTAL

        doc_uuid = uuid.UUID(document_id)
        ids = (await db.execute(update(DocumentChunk).where(
            DocumentChunk.document_id == doc_uuid, DocumentChunk.tenant_id == tenant_id,
            DocumentChunk.superseded_at.is_(None)).values(superseded_at=func.now())
            .returning(DocumentChunk.id))).scalars().all()
        await self._qdrant.mark_superseded(tenant_id=tenant_id, document_id=document_id)
        self._bm25.remove_chunks(tenant_id, {str(i) for i in ids})
        if ids:
            DOCUMENT_VERSIONS_SUPERSEDED_TOTAL.inc()
        return len(ids)

    async def delete_document(
        self,
        document_id: str,
        tenant_id: str,
        db: AsyncSession,
    ) -> int:
        """Delete all chunks for a document from both Qdrant and Postgres.

        Args:
            document_id: UUID string of the document to delete.
            tenant_id: Tenant scope for the deletion.
            db: Async SQLAlchemy session.

        Returns:
            Number of chunks deleted from Postgres.
        """
        # Delete from Qdrant
        await self._qdrant.delete_document(
            tenant_id=tenant_id,
            document_id=document_id,
        )

        # Delete from Postgres
        doc_uuid = uuid.UUID(document_id)
        stmt = select(DocumentChunk).where(
            DocumentChunk.document_id == doc_uuid,
            DocumentChunk.tenant_id == tenant_id,
        )
        result = await db.execute(stmt)
        chunks = result.scalars().all()

        for chunk in chunks:
            await db.delete(chunk)

        return len(chunks)
