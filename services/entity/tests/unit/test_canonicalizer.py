"""Canonicalizer (F02-T04).

Embeddings are REAL (Ollama nomic-embed-text through the guard's ``aembed``). Scripted
paths: provider failure (cannot be produced on demand) and the guard's C4 block.
"""
from __future__ import annotations

import uuid

import httpx
import pytest

from app.core.canonicalizer import _EMBEDDING_SIMILARITY_THRESHOLD, Canonicalizer
from app.core.ner_extractor import ExtractedEntity
from app.models.entity import CanonicalEntity
from shared.llm.guard import GuardBlocked
from shared.testing_guard import make_guard
from shared.testing_live import live_guard, require_ollama

TENANT = "live-test-tenant"


def _make_entity(entity_type="startup", canonical_name="Acme Corp", domain="acme.com",
                 confidence=0.9) -> CanonicalEntity:
    entity = CanonicalEntity()  # transient instance, no DB session
    entity.id = uuid.uuid4()
    entity.tenant_id = TENANT
    entity.entity_type = entity_type
    entity.canonical_name = canonical_name
    entity.domain = domain
    entity.aliases = []
    entity.metadata_json = {}
    entity.confidence = confidence
    entity.status = "active"
    entity.merged_into_id = None
    entity.neo4j_node_id = None
    return entity


def _extracted(name, entity_type="startup", context="", confidence=0.8) -> ExtractedEntity:
    return ExtractedEntity(entity_type=entity_type, name=name, confidence=confidence, context=context)


@pytest.fixture
def guard():
    require_ollama("nomic-embed-text")
    return live_guard(tenant=TENANT, purpose="entity")


async def _canon(guard, extracted, existing, cache=None):
    return await Canonicalizer().canonicalize(extracted=extracted, existing_entities=existing,
                                              llm=guard, embedding_cache=cache)


@pytest.mark.asyncio
async def test_domain_in_context_is_an_exact_match_without_embedding_call():
    guard, _ = make_guard(tenant=TENANT)  # no embedding is needed for a domain match
    matched, confidence = await _canon(guard, _extracted("Acme", context="Visit acme.com for more."),
                                       [_make_entity(domain="acme.com")])
    assert matched is not None and matched.canonical_name == "Acme Corp" and confidence == 1.0


@pytest.mark.asyncio
async def test_www_prefix_is_removed_correctly():
    """lstrip("www.") used to strip any leading w's: "www.wework.com" became "ework.com"."""
    guard, _ = make_guard(tenant=TENANT)
    matched, _c = await _canon(guard, _extracted("WeWork", context="see wework.com"),
                               [_make_entity(canonical_name="WeWork", domain="www.wework.com")])
    assert matched is not None


@pytest.mark.asyncio
async def test_live_identical_name_matches_by_embedding(guard):
    existing = [_make_entity(canonical_name="TechStart Inc", domain=None)]
    matched, confidence = await _canon(guard, _extracted("TechStart Inc"), existing)
    assert matched is existing[0] and confidence >= _EMBEDDING_SIMILARITY_THRESHOLD


@pytest.mark.asyncio
async def test_live_unrelated_names_do_not_match(guard):
    existing = [_make_entity(canonical_name="Zebra Technologies", domain=None)]
    assert await _canon(guard, _extracted("Apple"), existing) == (None, 0.0)


@pytest.mark.asyncio
async def test_live_spacing_variant_matches(guard):
    existing = [_make_entity(canonical_name="OpenAI", domain=None)]
    matched, confidence = await _canon(guard, _extracted("Open AI"), existing)
    assert matched is existing[0] and confidence >= 0.85


@pytest.mark.asyncio
async def test_live_same_name_different_type_is_not_merged(guard):
    """Fixed bug: stage 2 ignored entity_type, so an investor and a startup with the same
    name were merged (the old test passed only because embeddings were mocked empty)."""
    existing = [_make_entity(canonical_name="Northwind", entity_type="investor", domain=None)]
    assert await _canon(guard, _extracted("Northwind", entity_type="startup"), existing) == (None, 0.0)


@pytest.mark.asyncio
async def test_live_candidates_are_embedded_once_per_document(guard):
    existing = [_make_entity(canonical_name="Zebra Technologies", domain=None),
                _make_entity(canonical_name="Northwind Ventures", entity_type="investor", domain=None)]
    cache: dict = {}
    await _canon(guard, _extracted("Apple"), existing, cache)
    first = {k: v for k, v in cache.items()}
    await _canon(guard, _extracted("Banana Labs"), existing, cache)
    assert set(cache) == {e.id for e in existing} and all(cache[k] is first[k] for k in first)


@pytest.mark.asyncio
async def test_no_existing_entities_needs_no_call():
    guard, _ = make_guard(tenant=TENANT)
    assert await _canon(guard, _extracted("AnyStartup"), []) == (None, 0.0)


@pytest.mark.asyncio
async def test_failure_path_embedding_outage_raises_not_fuzzy_fallback(monkeypatch):
    """Old behaviour: [] → silent fuzzy-only matching → duplicate entities."""
    import shared.llm.embeddings as emb

    async def down(text, http=None):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(emb, "fetch_embedding", down)
    guard, _ = make_guard(tenant=TENANT)
    with pytest.raises(httpx.ConnectError):
        await _canon(guard, _extracted("Open AI"), [_make_entity(canonical_name="OpenAI", domain=None)])


@pytest.mark.asyncio
async def test_c4_in_a_name_is_blocked_before_embedding():
    guard, _ = make_guard(tenant=TENANT)
    with pytest.raises(GuardBlocked):
        await _canon(guard, _extracted("SSN 123-45-6789"), [_make_entity(domain=None)])
