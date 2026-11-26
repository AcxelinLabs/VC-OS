"""Pure-function confidence scoring utilities.

All functions are stateless and perform no I/O, making them trivially
testable and reusable across the canonicalisation pipeline.
"""
from __future__ import annotations

import math
import re

from rapidfuzz import fuzz


# ---------------------------------------------------------------------------
# Vector similarity
# ---------------------------------------------------------------------------


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Return the cosine similarity between two embedding vectors.

    Returns a value in [-1.0, 1.0].  For unit-normed embeddings the result
    is always in [0.0, 1.0].  Returns 0.0 if either vector has zero magnitude.
    """
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0

    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    mag_a = math.sqrt(sum(a * a for a in vec_a))
    mag_b = math.sqrt(sum(b * b for b in vec_b))

    if mag_a == 0.0 or mag_b == 0.0:
        return 0.0

    return dot / (mag_a * mag_b)


# ---------------------------------------------------------------------------
# Fuzzy name similarity
# ---------------------------------------------------------------------------


def fuzzy_name_score(name_a: str, name_b: str) -> float:
    """Return a normalised [0.0, 1.0] fuzzy match score for two entity names.

    Names are normalised first (lower-case, punctuation → space, whitespace collapsed),
    because rapidfuzz ≥3 applies no default processor. The score is the better of
    ``token_sort_ratio`` (word order ignored: "Open AI" vs "AI Open") and ``ratio`` on the
    space-free form (spacing ignored: "Open AI" vs "OpenAI").
    """
    a, b = _normalise_name(name_a or ""), _normalise_name(name_b or "")
    if not a or not b:
        return 0.0
    raw = max(fuzz.token_sort_ratio(a, b), fuzz.ratio(a.replace(" ", ""), b.replace(" ", "")))
    return raw / 100.0


def _normalise_name(name: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", name.lower()).split())


# ---------------------------------------------------------------------------
# Domain match score
# ---------------------------------------------------------------------------


def domain_match_score(domain_a: str | None, domain_b: str | None) -> float:
    """Return 1.0 if both domains are non-None and equal, otherwise 0.0.

    Domains are compared case-insensitively after stripping leading ``www.``.
    Returns 0.0 when either domain is None or empty.
    """
    if not domain_a or not domain_b:
        return 0.0

    def _normalise(d: str) -> str:
        d = d.strip().lower()
        if d.startswith("www."):
            d = d[4:]
        return d

    return 1.0 if _normalise(domain_a) == _normalise(domain_b) else 0.0


# ---------------------------------------------------------------------------
# Combined confidence
# ---------------------------------------------------------------------------


def compute_confidence(
    domain_score: float,
    embedding_similarity: float,
    fuzzy_score: float,
) -> float:
    """Compute a weighted confidence value in [0.0, 1.0].

    Weights:
        - domain match:          0.5  (hard signal — exact company domain)
        - embedding similarity:  0.3  (semantic signal)
        - fuzzy name score:      0.2  (lexical signal)

    Short-circuit: if ``domain_score == 1.0`` the result is always ``1.0``
    because an exact domain match is considered a definitive signal.
    """
    if domain_score >= 1.0:
        return 1.0

    weighted = (
        domain_score * 0.5
        + embedding_similarity * 0.3
        + fuzzy_score * 0.2
    )
    # Clamp to [0.0, 1.0] to guard against floating-point drift.
    return max(0.0, min(1.0, weighted))
