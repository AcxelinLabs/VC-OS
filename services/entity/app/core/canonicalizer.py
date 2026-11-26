"""Canonicalisation pipeline: match extracted entities to existing canonical records.

Resolution proceeds through three stages in descending priority:
  1. Domain exact-match  → confidence 1.0
  2. Embedding cosine similarity >= 0.92
  3. Fuzzy name ratio >= 0.85  AND  same entity_type

Embeddings go through the AI guard (``BoundGuard.aembed``: tenant check, C4 block,
content-free audit, metrics) — F02-T04. An embedding failure RAISES: the old code returned
``[]`` and silently fell back to fuzzy-only matching, creating duplicate canonical entities
that nobody was told about (F02-R-04 fail closed). The event consumer retries and
dead-letters a failing document.
"""
from __future__ import annotations

from app.core.confidence_scorer import cosine_similarity, fuzzy_name_score
from app.core.ner_extractor import ExtractedEntity
from app.models.entity import CanonicalEntity
from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger

logger = get_logger(__name__)

# Thresholds for automatic matching
_EMBEDDING_SIMILARITY_THRESHOLD = 0.92
_FUZZY_NAME_THRESHOLD = 0.85

PURPOSE = "entity.canonicalize"


class Canonicalizer:
    """Matches ExtractedEntity objects against existing CanonicalEntity records."""

    async def embed_names(self, llm: BoundGuard, names: list[str]) -> list[list[float]]:
        """Embedding vectors for *names* (one guarded call; raises on failure)."""
        bound = llm.for_purpose(PURPOSE)
        return await bound.aembed([bound.untrusted(n, source="record", ref="entity_name") for n in names])

    async def canonicalize(
        self,
        extracted: ExtractedEntity,
        existing_entities: list[CanonicalEntity],
        llm: BoundGuard,
        embedding_cache: dict | None = None,
    ) -> tuple[CanonicalEntity | None, float]:
        """Try to match *extracted* against *existing_entities* (the tenant's active records).

        ``embedding_cache`` maps a candidate's id to its vector; pass one dict per document so
        each candidate name is embedded once per document (it is never shared across
        tenants: the caller creates it inside one tenant-bound pass).

        Returns ``(matched_entity, confidence)``; ``(None, 0.0)`` when nothing matches.
        """
        if not existing_entities:
            return None, 0.0

        # Stage 1 — domain exact-match (hard signal).
        for candidate in existing_entities:
            if _domain_score_for_candidate(extracted, candidate) >= 1.0:
                logger.debug("Domain exact-match", candidate_id=str(candidate.id))
                return candidate, 1.0

        # Stage 2 — embedding cosine similarity.
        cache = embedding_cache if embedding_cache is not None else {}
        missing = [c for c in existing_entities if c.id not in cache]
        vectors = await self.embed_names(llm, [extracted.name] + [c.canonical_name for c in missing])
        embedding = vectors[0]
        for candidate, vector in zip(missing, vectors[1:]):
            cache[candidate.id] = vector

        best_entity: CanonicalEntity | None = None
        best_sim = 0.0
        for candidate in existing_entities:
            # Same type required, as in stage 3 (fixed 2026-11-18: identical names of different
            # types — an investor and a startup both called "Northwind" — were merged here).
            if candidate.entity_type != extracted.entity_type:
                continue
            sim = cosine_similarity(embedding, cache[candidate.id])
            if sim > best_sim:
                best_sim, best_entity = sim, candidate
        if best_sim >= _EMBEDDING_SIMILARITY_THRESHOLD and best_entity is not None:
            logger.debug("Embedding similarity match", candidate_id=str(best_entity.id), similarity=best_sim)
            return best_entity, best_sim

        # Stage 3 — fuzzy name match (same entity_type required).
        best_entity = None
        best_fuzzy = 0.0
        for candidate in existing_entities:
            if candidate.entity_type != extracted.entity_type:
                continue
            fscore = fuzzy_name_score(extracted.name, candidate.canonical_name)
            if fscore > best_fuzzy:
                best_fuzzy = fscore
                best_entity = candidate

        if best_fuzzy >= _FUZZY_NAME_THRESHOLD and best_entity is not None:
            logger.debug("Fuzzy name match", candidate_id=str(best_entity.id), fuzzy_score=best_fuzzy)
            return best_entity, best_fuzzy

        return None, 0.0


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------


def _domain_score_for_candidate(
    extracted: ExtractedEntity,
    candidate: CanonicalEntity,
) -> float:
    """Return 1.0 if *candidate* has a domain that appears in the extracted name or context."""
    if not candidate.domain:
        return 0.0

    domain = candidate.domain.lower().strip()
    if domain.startswith("www."):  # was lstrip("www."), which also stripped leading w's
        domain = domain[4:]
    if not domain:
        return 0.0

    if domain in extracted.context.lower() or domain in extracted.name.lower():
        return 1.0
    return 0.0
