"""The only place that calls the embedding provider (specs F02-NR-01, F02-T04).

Services embed through ``shared.llm.guard.GuardedLLM.aembed`` (tenant check, C4 block,
audit), which calls :func:`fetch_embedding`. Model and dimension are unchanged from the
previous direct calls; they come from the catalog (``local-embed`` class) — changing them
requires a re-index (F19-NR-12, catalog flag ``reindex_required_on_change``).
"""

from __future__ import annotations

import os

import httpx

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434")
def _embedding_model():
    # the catalog's active local-embed model (config/llm/models.yaml, F19-NR-01/12)
    from shared.llm.catalog import catalog

    models = catalog().of_class("local-embed")
    if not models:
        raise RuntimeError("no active embedding model in config/llm/models.yaml")
    return models[0]


EMBED_MODEL = _embedding_model().model
EMBED_DIM = _embedding_model().embedding_dimensions or 768


async def fetch_embedding(text: str, http: httpx.AsyncClient | None = None) -> list[float]:
    """Return the embedding vector for ``text`` (raises on provider errors)."""
    owns = http is None
    client = http or httpx.AsyncClient(timeout=30.0)
    try:
        resp = await client.post(f"{OLLAMA_BASE_URL}/api/embeddings", json={"model": EMBED_MODEL, "prompt": text})
        resp.raise_for_status()
        vector = resp.json()["embedding"]
    finally:
        if owns:
            await client.aclose()
    if not isinstance(vector, list) or not vector:
        raise ValueError("embedding provider returned no vector")
    return vector
