"""Reranker through the real AI guard (F02-T04)."""

import pytest

from app.core.reranker import Reranker
from shared.llm.guard import GuardBlocked
from shared.testing_guard import make_guard

CHUNKS = [(f"c{i}", f"passage {i} text", 1.0 / (i + 1)) for i in range(5)]


@pytest.mark.asyncio
async def test_reranks_with_validated_indices():
    guard, router = make_guard("[3, 1, 9, 1, 0]")       # 9 out of range, 1 duplicated → ignored
    result = await Reranker().rerank("growth?", CHUNKS, top_k=3, llm=guard)
    assert result.status == "ok" and [cid for cid, _ in result.ranked] == ["c3", "c1", "c0"]
    prompt = router.calls[0]["prompt"]
    assert 'source="user"' in prompt and prompt.count('source="document"') == 5


@pytest.mark.asyncio
async def test_small_result_sets_are_not_reranked():
    guard, router = make_guard("[0]")
    result = await Reranker().rerank("q", CHUNKS[:2], top_k=5, llm=guard)
    assert result.status == "not_needed" and router.calls == []
    assert result.ranked == [("c0", 1.0), ("c1", 0.5)]   # real RRF scores, not synthetic


@pytest.mark.asyncio
@pytest.mark.parametrize("responses, error", [(("no json", "still none"), None), (("[]",), None), ((), RuntimeError("down"))])
async def test_failure_keeps_retrieval_order_and_says_so(responses, error):
    guard, _ = make_guard(*responses, error=error)
    result = await Reranker().rerank("q", CHUNKS, top_k=3, llm=guard)
    assert result.status == "failed"
    assert result.ranked == [(cid, score) for cid, _, score in CHUNKS[:3]]


@pytest.mark.asyncio
async def test_c4_in_query_is_not_swallowed():
    guard, router = make_guard("[0]")
    with pytest.raises(GuardBlocked):
        await Reranker().rerank("customer SSN 123-45-6789", CHUNKS, top_k=3, llm=guard)
    assert router.calls == []


# ---- LIVE (real Claude via the routed task type, R-EV-08) -------------------------------

@pytest.mark.asyncio
async def test_live_most_relevant_passage_ranks_first():
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    from shared.testing_live import live_guard, require_live

    require_live("ANTHROPIC_API_KEY")
    chunks = [("c0", "Our office moved to a larger building in Austin last spring.", 0.9),
              ("c1", "The team grew from 12 to 38 employees during 2024.", 0.8),
              ("c2", "Annual recurring revenue reached $4.2M at the end of 2024, up from $1.4M.", 0.7),
              ("c3", "We sponsor a local robotics competition for students.", 0.6)]
    result = await Reranker().rerank("What was the company's ARR at the end of 2024?", chunks, top_k=2,
                                     llm=live_guard(purpose="rag"))
    assert result.status == "ok" and result.ranked[0][0] == "c2"
