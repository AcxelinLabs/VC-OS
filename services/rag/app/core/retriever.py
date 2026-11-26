from collections import defaultdict
from typing import Optional

from app.core.bm25_index import BM25Index
from app.core.embedder import Embedder
from app.core.qdrant_store import QdrantStore


def rrf_fusion(
    dense_results: list[tuple[str, float]],
    sparse_results: list[tuple[str, float]],
    k: int = 60,
) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion of dense and sparse retrieval results.

    RRF formula: score(d) = sum(1 / (k + rank(d))) for each ranking list.
    A document appearing in both lists scores higher than one in only one list.

    Args:
        dense_results: List of (chunk_id, score) from dense (vector) search.
        sparse_results: List of (chunk_id, score) from sparse (BM25) search.
        k: Constant to dampen the effect of high ranks. Default is 60.

    Returns:
        List of (chunk_id, rrf_score) sorted by descending score.
    """
    scores: dict[str, float] = defaultdict(float)

    for rank, (chunk_id, _) in enumerate(dense_results, 1):
        scores[chunk_id] += 1.0 / (k + rank)

    for rank, (chunk_id, _) in enumerate(sparse_results, 1):
        scores[chunk_id] += 1.0 / (k + rank)

    return sorted(scores.items(), key=lambda x: x[1], reverse=True)


class Retriever:
    """Hybrid retriever combining dense (Qdrant) and sparse (BM25) search via RRF."""

    def __init__(
        self,
        qdrant: QdrantStore,
        bm25: BM25Index,
        embedder: Embedder,
    ) -> None:
        self._qdrant = qdrant
        self._bm25 = bm25
        self._embedder = embedder

    async def retrieve(
        self,
        query: str,
        tenant_id: str,
        top_k: int = 10,
        doc_types: Optional[list[str]] = None,
        sensitivity_levels: Optional[list[str]] = None,
    ) -> list[tuple[str, float]]:
        """Retrieve the most relevant chunk IDs using hybrid RRF retrieval.

        Pipeline:
            1. Embed the query using the Embedder.
            2. Dense search via Qdrant (with tenant/sensitivity/doc_type filters).
            3. Sparse search via BM25 (tenant-scoped).
            4. Fuse results with RRF.
            5. Return top_k (chunk_id, rrf_score) pairs.

        Args:
            query: The user query string.
            tenant_id: Tenant scope for all searches.
            top_k: Number of results to return.
            doc_types: Optional doc_type filter applied to dense results.
            sensitivity_levels: Optional sensitivity filter applied to dense results.

        Returns:
            List of (chunk_id, rrf_score) sorted by descending score, limited to top_k.
        """
        # Step 1: Embed query
        query_vector = await self._embedder.embed_text(query, tenant_id=tenant_id)

        # Step 2: Dense search (Qdrant) — retrieve more candidates for fusion
        candidate_k = max(top_k * 3, 20)
        dense_results = await self._qdrant.search(
            query_vector=query_vector,
            tenant_id=tenant_id,
            top_k=candidate_k,
            doc_types=doc_types if doc_types else None,
            sensitivity_levels=sensitivity_levels if sensitivity_levels else None,
        )

        # Step 3: Sparse search (BM25)
        sparse_results = self._bm25.search(
            tenant_id=tenant_id,
            query=query,
            top_k=candidate_k,
        )

        # Step 4: RRF fusion
        fused = rrf_fusion(dense_results, sparse_results)

        # Step 5: Return top_k
        return fused[:top_k]
