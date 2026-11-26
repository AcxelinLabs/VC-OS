
from app.core.retriever import rrf_fusion


# ---------------------------------------------------------------------------
# rrf_fusion tests
# ---------------------------------------------------------------------------


def test_rrf_fusion_combines_both_lists():
    """A chunk appearing in both dense and sparse lists should outscore one that appears in only one."""
    dense = [("chunk_a", 0.9), ("chunk_b", 0.7)]
    sparse = [("chunk_a", 12.0), ("chunk_c", 8.0)]

    results = rrf_fusion(dense, sparse)
    result_ids = [cid for cid, _ in results]
    result_scores = {cid: score for cid, score in results}

    # chunk_a appears in both lists — must have the highest score
    assert result_ids[0] == "chunk_a"
    # chunk_a score > chunk_b score (chunk_b only in dense)
    assert result_scores["chunk_a"] > result_scores["chunk_b"]
    # chunk_a score > chunk_c score (chunk_c only in sparse)
    assert result_scores["chunk_a"] > result_scores["chunk_c"]


def test_rrf_fusion_empty_dense_uses_sparse_only():
    """When dense is empty, results should be derived from sparse only."""
    dense = []
    sparse = [("chunk_x", 1.0)]

    results = rrf_fusion(dense, sparse)

    assert len(results) == 1
    chunk_id, score = results[0]
    assert chunk_id == "chunk_x"
    # Score should be 1 / (60 + 1) = 1/61
    expected_score = 1.0 / (60 + 1)
    assert abs(score - expected_score) < 1e-9


def test_rrf_fusion_empty_sparse_uses_dense_only():
    """When sparse is empty, results should be derived from dense only."""
    dense = [("chunk_y", 0.95)]
    sparse = []

    results = rrf_fusion(dense, sparse)

    assert len(results) == 1
    chunk_id, score = results[0]
    assert chunk_id == "chunk_y"
    expected_score = 1.0 / (60 + 1)
    assert abs(score - expected_score) < 1e-9


def test_rrf_fusion_scores_decrease_with_rank():
    """RRF scores should decrease as rank increases when all items come from the same list."""
    # Five items only in dense — scores should decrease with rank
    dense = [
        ("a", 0.99),
        ("b", 0.88),
        ("c", 0.77),
        ("d", 0.66),
        ("e", 0.55),
    ]
    sparse = []

    results = rrf_fusion(dense, sparse)
    scores = [score for _, score in results]

    for i in range(len(scores) - 1):
        assert scores[i] >= scores[i + 1], (
            f"Score at rank {i} ({scores[i]}) should be >= score at rank {i+1} ({scores[i+1]})"
        )


def test_rrf_fusion_k_parameter_affects_scores():
    """A smaller k should produce higher raw scores than the default k=60."""
    dense = [("chunk_1", 0.9)]
    sparse = []

    results_default_k = rrf_fusion(dense, sparse, k=60)
    results_small_k = rrf_fusion(dense, sparse, k=1)

    score_default = dict(results_default_k)["chunk_1"]
    score_small = dict(results_small_k)["chunk_1"]

    # 1/(1+1) = 0.5  vs  1/(60+1) ≈ 0.016
    assert score_small > score_default


def test_rrf_fusion_both_empty():
    """Both empty inputs should produce an empty result."""
    results = rrf_fusion([], [])
    assert results == []


def test_rrf_fusion_result_is_sorted_descending():
    """Output should always be sorted by score in descending order."""
    dense = [("a", 0.9), ("b", 0.5), ("c", 0.3)]
    sparse = [("b", 5.0), ("d", 3.0)]

    results = rrf_fusion(dense, sparse)
    scores = [score for _, score in results]

    assert scores == sorted(scores, reverse=True)


def test_rrf_fusion_no_duplicates_in_output():
    """Each chunk ID should appear at most once in the output."""
    dense = [("a", 0.9), ("a", 0.8)]  # same id twice (degenerate input)
    sparse = [("a", 5.0)]

    results = rrf_fusion(dense, sparse)
    ids = [cid for cid, _ in results]

    # Unique IDs only — dict accumulation handles duplicates
    assert len(ids) == len(set(ids))
