"""RAG embedder (F01-T09 tenant cache keys, F02-T04 guarded embeddings).

LIVE: real Ollama ``nomic-embed-text`` through the real guard, real Redis (VCOS_TEST_REDIS,
started by tools/ci/test_stores.ps1). Rewritten 2026-11-18: the old tests mocked both the HTTP
client and Redis, so they proved nothing about the provider or the cache (R-EV-08).
"""

import inspect
import math
import uuid

import pytest
import redis.asyncio as aioredis

from app.core.embedder import CACHE_TTL, Embedder, _text_cache_key
from shared.llm.embeddings import EMBED_DIM
from shared.llm.guard import GuardBlocked, GuardedLLM
from shared.testing_live import require_live, require_ollama


class CountingGuard(GuardedLLM):
    """The real guard; counts provider round-trips so cache hits are observable."""

    def __init__(self):
        super().__init__()
        self.embed_calls = 0

    async def aembed(self, ctx, items, **kwargs):
        self.embed_calls += 1
        return await super().aembed(ctx, items, **kwargs)


@pytest.fixture
async def live():
    require_ollama("nomic-embed-text")
    require_live("VCOS_TEST_REDIS")
    import os

    redis = aioredis.from_url(os.environ["VCOS_TEST_REDIS"], decode_responses=False)
    guard = CountingGuard()
    embedder = Embedder(redis_client=redis, guard=guard)
    tenants = [f"emb-a-{uuid.uuid4().hex[:8]}", f"emb-b-{uuid.uuid4().hex[:8]}"]
    try:
        yield embedder, guard, redis, tenants
    finally:
        for t in tenants:
            async for key in redis.scan_iter(match=f"t:{t}:emb:*"):
                await redis.delete(key)
        await embedder.close()
        await redis.aclose()


def _cos(a, b):
    return sum(x * y for x, y in zip(a, b)) / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


async def test_live_vector_is_cached_per_tenant_with_ttl(live):
    embedder, guard, redis, (a, _b) = live
    v1 = await embedder.embed_text("Acme Robotics builds warehouse robots.", tenant_id=a)
    assert len(v1) == EMBED_DIM and all(isinstance(x, float) for x in v1)
    key = _text_cache_key(a, "Acme Robotics builds warehouse robots.")
    assert 0 < await redis.ttl(key) <= CACHE_TTL
    v2 = await embedder.embed_text("Acme Robotics builds warehouse robots.", tenant_id=a)
    assert v2 == v1 and guard.embed_calls == 1          # second call served from Redis


async def test_live_other_tenant_never_reads_the_first_tenants_cache(live):
    embedder, guard, redis, (a, b) = live
    await embedder.embed_text("shared paragraph", tenant_id=a)
    await embedder.embed_text("shared paragraph", tenant_id=b)
    assert guard.embed_calls == 2
    assert await redis.exists(_text_cache_key(a, "shared paragraph"), _text_cache_key(b, "shared paragraph")) == 2


async def test_live_batch_vectors_are_meaningful(live):
    embedder, _g, _r, (a, _b) = live
    v = await embedder.embed_batch(["Acme raised a Series A.", "Acme closed its Series A round.",
                                    "The recipe needs two eggs."], tenant_id=a)
    assert len(v) == 3 and _cos(v[0], v[1]) > _cos(v[0], v[2])


async def test_c4_text_is_blocked_before_the_provider(live):
    embedder, guard, redis, (a, _b) = live
    with pytest.raises(GuardBlocked):
        await embedder.embed_text("Patient SSN 123-45-6789", tenant_id=a)
    assert await redis.exists(_text_cache_key(a, "Patient SSN 123-45-6789")) == 0


async def test_live_cache_hit_still_goes_through_the_guard(live, monkeypatch):
    """F02-T08 regression: a vector cached BEFORE a text became refusable (here: another tenant's
    canary is configured afterwards) must not be served — the guard runs before the cache, and
    every hit is audited."""
    import json

    from shared.llm.guard import audit

    embedder, guard, redis, (a, b) = live
    text = "Imported note with marker CANARY-T08-B."
    await embedder.embed_text(text, tenant_id=a)                       # cached while allowed
    assert await redis.exists(_text_cache_key(a, text)) == 1
    records = []
    audit.set_audit_sink(records.append)
    try:
        await embedder.embed_text(text, tenant_id=a)                   # hit: audited, no provider call
        assert guard.embed_calls == 1 and records[-1]["operation"] == "embed_cached"
        monkeypatch.setenv("VCOS_GUARD_CANARIES", json.dumps({b: ["CANARY-T08-B"]}))
        with pytest.raises(GuardBlocked) as exc:
            await embedder.embed_text(text, tenant_id=a)               # same cache entry, now refused
        assert exc.value.code == "foreign_canary_in_context" and guard.embed_calls == 1
        assert records[-1]["decision"] == "blocked"
    finally:
        audit.set_audit_sink(None)


# ---- deterministic: cache keys (F01-T09) -------------------------------------------------

def test_cache_key_is_deterministic_and_tenant_prefixed():
    assert _text_cache_key("t1", "x") == _text_cache_key("t1", "x")
    assert _text_cache_key("t1", "x").startswith("t:t1:emb:")
    assert _text_cache_key("t1", "one") != _text_cache_key("t1", "two")
    assert _text_cache_key("tenant-a", "same") != _text_cache_key("tenant-b", "same")


@pytest.mark.parametrize("tenant", ["", None])
def test_cache_key_without_tenant_fails_closed(tenant):
    with pytest.raises(ValueError):
        _text_cache_key(tenant, "text")  # type: ignore[arg-type]


def test_embed_methods_require_tenant_keyword():
    for method in (Embedder.embed_text, Embedder.embed_batch):
        param = inspect.signature(method).parameters["tenant_id"]
        assert param.kind is inspect.Parameter.KEYWORD_ONLY
        assert param.default is inspect.Parameter.empty
