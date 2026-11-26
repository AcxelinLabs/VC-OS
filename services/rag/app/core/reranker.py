"""LLM reranking of retrieved chunks through the AI guard (specs F02-T04)."""

from __future__ import annotations

from dataclasses import dataclass

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard, GuardBlocked
from shared.utils.logging import get_logger

logger = get_logger(__name__)

INSTRUCTIONS = (
    "Rank the passages (the 'document' items, ids are 0-based positions) by relevance to the query "
    "(the 'user' item), most relevant first. Reply with ONLY a JSON array of the passage positions, "
    "for example [2, 0, 1]."
)


@dataclass
class RerankResult:
    ranked: list[tuple[str, float]]   # (chunk_id, score), best first
    status: str                       # ok | not_needed | failed


class Reranker:
    """Reranks retrieved chunks with the model.

    If reranking fails (model unavailable, or invalid output twice), the chunks keep their
    retrieval (RRF) order and RRF scores, and ``status`` says ``failed`` — no synthetic
    relevance scores are invented. A guard block (C4 content) is not swallowed.
    """

    async def rerank(
        self,
        query: str,
        chunks: list[tuple[str, str, float]],  # (chunk_id, text, rrf_score) in RRF order
        top_k: int,
        llm: BoundGuard,
    ) -> RerankResult:
        if not chunks:
            return RerankResult([], "not_needed")
        if len(chunks) <= top_k:
            return RerankResult([(cid, score) for cid, _, score in chunks], "not_needed")

        n = len(chunks)
        untrusted = [llm.untrusted(query, source="user", ref="query")] + [
            llm.untrusted(text[:500], source="document", ref=str(i)) for i, (_, text, _) in enumerate(chunks)
        ]
        try:
            result = llm.for_purpose("rag.rerank").complete(
                TaskType.ANALYSIS, INSTRUCTIONS, untrusted=untrusted, max_tokens=256, output=list[int])
        except GuardBlocked:
            raise
        except Exception as exc:  # noqa: BLE001 — degrade to retrieval order, say so
            logger.warning("rerank_failed", error_type=type(exc).__name__)  # no query text in logs
            return RerankResult([(cid, score) for cid, _, score in chunks[:top_k]], "failed")

        seen: set[int] = set()
        order = [i for i in result.data if 0 <= i < n and not (i in seen or seen.add(i))]
        if not order:
            logger.warning("rerank_failed", error_type="NoValidIndices")
            return RerankResult([(cid, score) for cid, _, score in chunks[:top_k]], "failed")
        total = len(order)
        ranked = [(chunks[i][0], max(1.0 - (rank / max(total - 1, 1)) * 0.9, 0.1))
                  for rank, i in enumerate(order[:top_k])]
        return RerankResult(ranked, "ok")
