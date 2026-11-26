import os
import uuid
from typing import Optional

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchAny,
    MatchValue,
    PointStruct,
    VectorParams,
)

from app.models.document_chunk import DocumentChunk
from shared.llm.embeddings import EMBED_DIM, EMBED_MODEL

COLLECTION = os.getenv("QDRANT_COLLECTION", "vc_documents")
# the catalog's active embedding model decides the vector size (F19-NR-12)
VECTOR_SIZE = EMBED_DIM


class ReindexRequired(RuntimeError):
    """The collection's vectors have a different size than the catalog's embedding model: the
    embedding model was changed without re-indexing. Search would be meaningless, so start-up
    fails (catalog flag ``reindex_required_on_change``)."""


class QdrantStore:
    """Manages vector storage and retrieval in Qdrant."""

    def __init__(self, host: str, port: int) -> None:
        self._host = host
        self._port = port
        self._client: Optional[AsyncQdrantClient] = None

    def _get_client(self) -> AsyncQdrantClient:
        if self._client is None:
            self._client = AsyncQdrantClient(host=self._host, port=self._port)
        return self._client

    async def ensure_collection(self) -> None:
        """Create the Qdrant collection if it does not exist; refuse an existing collection whose
        vector size differs from the catalog embedding model (:class:`ReindexRequired`).

        Cosine distance; vector size = the catalog ``local-embed`` model's dimensions.
        """
        client = self._get_client()
        existing = await client.get_collections()
        existing_names = {c.name for c in existing.collections}

        if COLLECTION not in existing_names:
            await client.create_collection(
                collection_name=COLLECTION,
                vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
            )
            return
        info = await client.get_collection(COLLECTION)
        vectors = info.config.params.vectors
        size = vectors.size if hasattr(vectors, "size") else None
        if size != VECTOR_SIZE:
            raise ReindexRequired(
                f"Qdrant collection {COLLECTION!r} holds {size}-dimension vectors but the catalog embedding model "
                f"{EMBED_MODEL!r} produces {VECTOR_SIZE}: re-index the documents into a new collection "
                "(config/llm/models.yaml reindex_required_on_change)")

    async def upsert_chunks(
        self,
        chunks: list[DocumentChunk],
        vectors: list[list[float]],
    ) -> None:
        """Upsert chunk vectors and payloads into Qdrant.

        Each point payload includes tenant_id, document_id, chunk_id,
        doc_type, sensitivity, and a short text preview.

        Args:
            chunks: List of DocumentChunk ORM objects.
            vectors: Corresponding embedding vectors (same length as chunks).
        """
        client = self._get_client()
        points: list[PointStruct] = []

        for chunk, vector in zip(chunks, vectors):
            point_id = str(chunk.qdrant_point_id or uuid.uuid4())
            payload = {
                "tenant_id": chunk.tenant_id,
                "document_id": str(chunk.document_id),
                "chunk_id": str(chunk.id),
                "doc_type": chunk.doc_type,
                "sensitivity": chunk.sensitivity,
                "text_preview": chunk.text[:200],
            }
            points.append(
                PointStruct(
                    id=point_id,
                    vector=vector,
                    payload=payload,
                )
            )

        if points:
            await client.upsert(collection_name=COLLECTION, points=points)

    async def search(
        self,
        query_vector: list[float],
        tenant_id: str,
        top_k: int = 20,
        doc_types: Optional[list[str]] = None,
        sensitivity_levels: Optional[list[str]] = None,
    ) -> list[tuple[str, float]]:
        """Search for similar vectors, filtered by tenant and optionally doc_type/sensitivity.

        Args:
            query_vector: The query embedding vector.
            tenant_id: Tenant ID to scope the search.
            top_k: Maximum number of results to return.
            doc_types: Optional list of doc_type values to filter on.
            sensitivity_levels: Optional list of sensitivity values to filter on.

        Returns:
            List of (chunk_id, score) tuples sorted by descending score.
        """
        client = self._get_client()

        must_conditions = [
            FieldCondition(key="tenant_id", match=MatchValue(value=tenant_id))
        ]

        if sensitivity_levels:
            must_conditions.append(
                FieldCondition(key="sensitivity", match=MatchAny(any=sensitivity_levels))
            )

        if doc_types:
            must_conditions.append(
                FieldCondition(key="doc_type", match=MatchAny(any=doc_types))
            )

        # F30-T14: chunks of a superseded document version are kept but never returned
        search_filter = Filter(must=must_conditions,
                               must_not=[FieldCondition(key="superseded", match=MatchValue(value=True))])

        # qdrant-client >= 1.16 has no ``search``; ``query_points`` is the supported API (found by
        # the F02-T08 end-to-end suite: every /v1/retrieve failed with AttributeError, 2026-11-19).
        response = await client.query_points(
            collection_name=COLLECTION,
            query=query_vector,
            query_filter=search_filter,
            limit=top_k,
            with_payload=["chunk_id"],
        )

        # Return CHUNK ids (the payload), not Qdrant point ids: the point id is a separate uuid
        # (DocumentChunk.qdrant_point_id), and the retriever fuses these with BM25 chunk ids and
        # loads chunks from Postgres by chunk id — point ids matched nothing (fixed 2026-11-19).
        return [(str((hit.payload or {}).get("chunk_id") or hit.id), hit.score) for hit in response.points]

    async def delete_document(self, tenant_id: str, document_id: str) -> None:
        """Delete all Qdrant points belonging to a specific document.

        Args:
            tenant_id: Tenant scope for the deletion.
            document_id: Document whose chunks should be removed.
        """
        from qdrant_client.models import FilterSelector

        client = self._get_client()

        delete_filter = Filter(
            must=[
                FieldCondition(key="tenant_id", match=MatchValue(value=tenant_id)),
                FieldCondition(key="document_id", match=MatchValue(value=document_id)),
            ]
        )

        await client.delete(
            collection_name=COLLECTION,
            points_selector=FilterSelector(filter=delete_filter),
        )

    async def mark_superseded(self, tenant_id: str, document_id: str) -> None:
        """F30-T14: flag every point of a document version that a newer version replaced. The points
        stay (audit); ``search`` excludes them."""
        from qdrant_client.models import FilterSelector

        await self._get_client().set_payload(
            collection_name=COLLECTION, payload={"superseded": True},
            points=FilterSelector(filter=Filter(must=[
                FieldCondition(key="tenant_id", match=MatchValue(value=tenant_id)),
                FieldCondition(key="document_id", match=MatchValue(value=document_id)),
            ])))

    async def close(self) -> None:
        """Close the Qdrant client connection."""
        if self._client is not None:
            await self._client.close()
