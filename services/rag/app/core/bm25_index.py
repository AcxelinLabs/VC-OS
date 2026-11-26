from rank_bm25 import BM25Okapi


class BM25Index:
    """In-memory BM25 sparse retrieval index, keyed per tenant.

    Stores one BM25Okapi index per tenant_id. Supports building from scratch
    and adding new chunks (triggers a full rebuild for simplicity).
    """

    def __init__(self) -> None:
        self._index: dict[str, BM25Okapi] = {}
        self._chunk_ids: dict[str, list[str]] = {}
        self._corpus: dict[str, list[list[str]]] = {}  # tokenized texts per tenant

    def _tokenize(self, text: str) -> list[str]:
        """Tokenize text by lowercasing and splitting on whitespace."""
        return text.lower().split()

    def build(self, tenant_id: str, chunks: list[tuple[str, str]]) -> None:
        """Build (or rebuild) the BM25 index for a tenant from scratch.

        Args:
            tenant_id: The tenant to build the index for.
            chunks: List of (chunk_id, text) tuples.
        """
        if not chunks:
            return

        ids = [chunk_id for chunk_id, _ in chunks]
        tokenized = [self._tokenize(text) for _, text in chunks]

        self._chunk_ids[tenant_id] = ids
        self._corpus[tenant_id] = tokenized
        self._index[tenant_id] = BM25Okapi(tokenized)

    def search(self, tenant_id: str, query: str, top_k: int = 20) -> list[tuple[str, float]]:
        """Return the top-k matching chunk IDs and BM25 scores for a query.

        Args:
            tenant_id: The tenant whose index to search.
            query: Query string to search for.
            top_k: Maximum number of results to return.

        Returns:
            List of (chunk_id, score) tuples sorted by descending score.
            Returns an empty list if no index exists for the tenant.
        """
        if tenant_id not in self._index:
            return []

        bm25 = self._index[tenant_id]
        chunk_ids = self._chunk_ids[tenant_id]
        tokenized_query = self._tokenize(query)

        scores = bm25.get_scores(tokenized_query)

        # Pair scores with chunk IDs and sort descending
        scored = list(zip(chunk_ids, scores.tolist()))
        scored.sort(key=lambda x: x[1], reverse=True)

        return scored[:top_k]

    def add_chunks(self, tenant_id: str, new_chunks: list[tuple[str, str]]) -> None:
        """Add new chunks to a tenant's index, rebuilding the index.

        If no existing index is found for the tenant, creates one from scratch.

        Args:
            tenant_id: The tenant to update.
            new_chunks: List of (chunk_id, text) tuples to add.
        """
        if not new_chunks:
            return

        existing_ids = self._chunk_ids.get(tenant_id, [])
        existing_corpus = self._corpus.get(tenant_id, [])

        new_ids = [chunk_id for chunk_id, _ in new_chunks]
        new_tokenized = [self._tokenize(text) for _, text in new_chunks]

        all_ids = existing_ids + new_ids
        all_corpus = existing_corpus + new_tokenized

        self._chunk_ids[tenant_id] = all_ids
        self._corpus[tenant_id] = all_corpus
        self._index[tenant_id] = BM25Okapi(all_corpus)

    def drop_tenant(self, tenant_id: str) -> int:
        """Forget everything held in memory for a tenant (F01-T11 erasure). Returns chunk count."""
        removed = len(self._chunk_ids.pop(tenant_id, []))
        self._corpus.pop(tenant_id, None)
        self._index.pop(tenant_id, None)
        return removed

    def remove_chunks(self, tenant_id: str, chunk_ids: set[str]) -> int:
        """Remove chunks (e.g. of a document deleted under retention, F29-NR-16); rebuilds the
        tenant's index. Returns how many were removed."""
        ids = self._chunk_ids.get(tenant_id, [])
        keep = [i for i, cid in enumerate(ids) if cid not in chunk_ids]
        removed = len(ids) - len(keep)
        if not removed:
            return 0
        if not keep:
            self.drop_tenant(tenant_id)
            return removed
        corpus = self._corpus[tenant_id]
        self._chunk_ids[tenant_id] = [ids[i] for i in keep]
        self._corpus[tenant_id] = [corpus[i] for i in keep]
        self._index[tenant_id] = BM25Okapi(self._corpus[tenant_id])
        return removed

