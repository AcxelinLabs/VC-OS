import hashlib
import os
from typing import Optional

import httpx
import redis.asyncio as aioredis

from shared.llm.guard import GuardContext, GuardedLLM, Untrusted, guarded_llm

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
BATCH_SIZE = 32
CACHE_TTL = 7 * 24 * 3600  # 7 days in seconds


def _text_cache_key(tenant_id: str, text: str) -> str:
    """Compute a deterministic, tenant-scoped Redis cache key for the given text.

    Keys are prefixed with the tenant so one tenant's cache hits cannot reveal
    that another tenant embedded the same text (specs F01-NR-09 / F01-T09).
    """
    if not tenant_id:
        raise ValueError("tenant_id is required for embedding cache keys")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return f"t:{tenant_id}:emb:{digest}"


class Embedder:
    """Generates text embeddings via Ollama with Redis caching."""

    def __init__(
        self,
        redis_client: Optional[aioredis.Redis] = None,
        http_client: Optional[httpx.AsyncClient] = None,
        guard: Optional[GuardedLLM] = None,
    ) -> None:
        self._guard = guard or guarded_llm
        self._redis = redis_client
        self._http = http_client
        self._owns_http = http_client is None
        self._owns_redis = redis_client is None

    async def _get_redis(self) -> aioredis.Redis:
        if self._redis is None:
            self._redis = await aioredis.from_url(REDIS_URL, decode_responses=False)
        return self._redis

    async def _get_http(self) -> httpx.AsyncClient:
        if self._http is None:
            self._http = httpx.AsyncClient(timeout=30.0)
        return self._http

    async def _fetch_embedding(self, text: str, tenant_id: str) -> list[float]:
        """Embed through the AI guard (F02-NR-01): tenant check, C4 block, audit record.

        The provider HTTP call lives only in ``shared/llm/embeddings.py``; this service no
        longer talks to the embedding endpoint directly. Raises ``GuardBlocked`` for C4 text.
        """
        http = await self._get_http()
        ctx = GuardContext(tenant_id=tenant_id, purpose="rag.embed")
        vectors = await self._guard.aembed(ctx, [Untrusted(text=text, tenant_id=tenant_id)], http=http)
        return vectors[0]

    async def embed_text(self, text: str, *, tenant_id: str) -> list[float]:
        """Return the embedding vector for a single text string.

        Checks Redis cache first. On a cache miss, calls Ollama and stores
        the result with a 7-day TTL.

        Args:
            text: Input text to embed.

        Returns:
            List of floats with length EMBED_DIM (768).
        """
        import json

        redis = await self._get_redis()
        cache_key = _text_cache_key(tenant_id, text)

        # Guard checks (tenant, C4, foreign canary) run on EVERY request, before the cache:
        # a cached vector used to skip the guard and its audit entirely (fixed 2026-11-19, F02-T08).
        ctx = GuardContext(tenant_id=tenant_id, purpose="rag.embed")
        self._guard.check_embed_inputs(ctx, [Untrusted(text=text, tenant_id=tenant_id)])
        cached = await redis.get(cache_key)
        if cached is not None:
            self._guard.record_embed_cache_hit(ctx, 1)
            return json.loads(cached)

        vector = await self._fetch_embedding(text, tenant_id)
        await redis.setex(cache_key, CACHE_TTL, json.dumps(vector))
        return vector

    async def embed_batch(self, texts: list[str], *, tenant_id: str) -> list[list[float]]:
        """Return embedding vectors for a list of texts.

        Processes texts in batches of BATCH_SIZE (32) to avoid overwhelming
        the Ollama API. Each individual text still benefits from Redis caching
        via embed_text.

        Args:
            texts: List of input texts to embed.

        Returns:
            List of embedding vectors in the same order as the input.
        """
        results: list[list[float]] = []

        for batch_start in range(0, len(texts), BATCH_SIZE):
            batch = texts[batch_start : batch_start + BATCH_SIZE]
            batch_vectors = []
            for text in batch:
                vector = await self.embed_text(text, tenant_id=tenant_id)
                batch_vectors.append(vector)
            results.extend(batch_vectors)

        return results

    async def close(self) -> None:
        """Close owned HTTP and Redis clients."""
        if self._owns_http and self._http is not None:
            await self._http.aclose()
        if self._owns_redis and self._redis is not None:
            await self._redis.aclose()
