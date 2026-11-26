"""Unit tests for app.core.confidence_scorer — pure functions, no I/O."""
from __future__ import annotations

import math


from app.core.confidence_scorer import (
    compute_confidence,
    cosine_similarity,
    domain_match_score,
    fuzzy_name_score,
)


# ---------------------------------------------------------------------------
# cosine_similarity
# ---------------------------------------------------------------------------


def test_cosine_similarity_identical_vectors():
    """A vector compared with itself must yield 1.0."""
    vec = [1.0, 2.0, 3.0, 4.0]
    result = cosine_similarity(vec, vec)
    assert math.isclose(result, 1.0, rel_tol=1e-9)


def test_cosine_similarity_orthogonal_vectors():
    """Orthogonal vectors must yield 0.0."""
    vec_a = [1.0, 0.0, 0.0]
    vec_b = [0.0, 1.0, 0.0]
    result = cosine_similarity(vec_a, vec_b)
    assert math.isclose(result, 0.0, abs_tol=1e-9)


def test_cosine_similarity_zero_vector_returns_zero():
    """A zero-magnitude vector must yield 0.0 (avoid division by zero)."""
    result = cosine_similarity([0.0, 0.0], [1.0, 2.0])
    assert result == 0.0


def test_cosine_similarity_unit_vectors():
    """Parallel unit vectors must yield 1.0."""
    vec = [1.0 / math.sqrt(3)] * 3
    result = cosine_similarity(vec, vec)
    assert math.isclose(result, 1.0, rel_tol=1e-9)


def test_cosine_similarity_mismatched_lengths_returns_zero():
    """Vectors of different lengths must yield 0.0."""
    result = cosine_similarity([1.0, 2.0], [1.0, 2.0, 3.0])
    assert result == 0.0


# ---------------------------------------------------------------------------
# fuzzy_name_score
# ---------------------------------------------------------------------------


def test_fuzzy_name_score_exact_match():
    """Identical strings must score 1.0."""
    result = fuzzy_name_score("OpenAI", "OpenAI")
    assert math.isclose(result, 1.0, rel_tol=1e-9)


def test_fuzzy_name_score_similar():
    """Similar strings (whitespace difference) must score above 0.8."""
    result = fuzzy_name_score("Open AI", "OpenAI")
    assert result >= 0.8, f"Expected >= 0.8, got {result}"


def test_fuzzy_name_score_different():
    """Completely different strings must score below 0.3."""
    result = fuzzy_name_score("Apple", "Zebra")
    assert result < 0.3, f"Expected < 0.3, got {result}"


def test_fuzzy_name_score_empty_returns_zero():
    """Empty string inputs must yield 0.0."""
    assert fuzzy_name_score("", "OpenAI") == 0.0
    assert fuzzy_name_score("OpenAI", "") == 0.0
    assert fuzzy_name_score("", "") == 0.0


def test_fuzzy_name_score_case_insensitive():
    """Token sort ratio ignores case; 'openai' vs 'OPENAI' should score 1.0."""
    result = fuzzy_name_score("openai", "OPENAI")
    assert math.isclose(result, 1.0, rel_tol=1e-9)


# ---------------------------------------------------------------------------
# domain_match_score
# ---------------------------------------------------------------------------


def test_domain_match_exact():
    """Identical domains must score 1.0."""
    result = domain_match_score("openai.com", "openai.com")
    assert result == 1.0


def test_domain_match_with_www_prefix():
    """www. prefix must be stripped before comparison."""
    result = domain_match_score("www.openai.com", "openai.com")
    assert result == 1.0


def test_domain_match_different():
    """Different domains must score 0.0."""
    result = domain_match_score("openai.com", "anthropic.com")
    assert result == 0.0


def test_domain_match_none_both():
    """Both None must score 0.0."""
    result = domain_match_score(None, None)
    assert result == 0.0


def test_domain_match_one_none():
    """One None must score 0.0."""
    assert domain_match_score("openai.com", None) == 0.0
    assert domain_match_score(None, "openai.com") == 0.0


def test_domain_match_empty_string():
    """Empty strings must score 0.0."""
    assert domain_match_score("", "openai.com") == 0.0
    assert domain_match_score("openai.com", "") == 0.0


# ---------------------------------------------------------------------------
# compute_confidence
# ---------------------------------------------------------------------------


def test_compute_confidence_domain_shortcircuits():
    """When domain_score is 1.0 the result must always be 1.0."""
    result = compute_confidence(domain_score=1.0, embedding_similarity=0.0, fuzzy_score=0.0)
    assert result == 1.0


def test_compute_confidence_weighted_average():
    """Validate the 0.5/0.3/0.2 weighted formula."""
    # domain=0, embedding=1.0, fuzzy=1.0 → 0*0.5 + 1*0.3 + 1*0.2 = 0.5
    result = compute_confidence(domain_score=0.0, embedding_similarity=1.0, fuzzy_score=1.0)
    assert math.isclose(result, 0.5, rel_tol=1e-9)


def test_compute_confidence_all_zeros():
    """All-zero inputs must yield 0.0."""
    result = compute_confidence(0.0, 0.0, 0.0)
    assert result == 0.0


def test_compute_confidence_clamped_to_one():
    """Result must never exceed 1.0 even with supra-1 inputs."""
    result = compute_confidence(0.0, 2.0, 2.0)
    assert result <= 1.0


def test_compute_confidence_partial_domain():
    """Partial domain score (0 < d < 1) uses weighted formula, no short-circuit."""
    result = compute_confidence(domain_score=0.5, embedding_similarity=0.0, fuzzy_score=0.0)
    assert math.isclose(result, 0.25, rel_tol=1e-9)  # 0.5 * 0.5 = 0.25
