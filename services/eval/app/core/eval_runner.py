"""EvalRunner — orchestrates eval runs against a dataset.

Workflow
--------
1. Load the EvalDataset by ID from the database.
2. For each question in the dataset, build a QuestionScoringInput.
   - If a rag_endpoint is provided, call it to get the answer and retrieved
     contexts.  Otherwise the question items must already carry that data.
3. Score every item with RAGASScorer (retrieval precision/recall + LLM judges).
4. Run hallucination detection on each answer.
5. Persist an EvalResult record and return it.

The runner is intentionally synchronous at the LLM-call level (Claude SDK is
sync) but wrapped in run_in_threadpool at the API layer so FastAPI's async
event loop is not blocked.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger

from app.core.hallucination import HallucinationDetector
from app.core.ragas_scorer import QuestionScoringInput, RAGASScorer
from app.models.eval_dataset import EvalDataset
from app.models.eval_result import EvalResult

logger = get_logger(__name__)


@dataclass
class EvalRunConfig:
    """Configuration for a single eval run."""

    dataset_id: uuid.UUID
    tenant_id: str
    run_by: str
    llm: BoundGuard  # guard bound to the caller's tenant (F02) — judges go through it
    rag_endpoint: str | None = None


async def _load_dataset(
    session: AsyncSession, dataset_id: uuid.UUID, *, tenant_id: str
) -> EvalDataset:
    """Load a dataset of the given tenant; another tenant's dataset is 'not found'.

    specs F01-T14, finding 4 in specs/features/F01-tenant-isolation/design.md §6.2.
    """
    from sqlalchemy import select

    result = await session.execute(
        select(EvalDataset).where(
            EvalDataset.id == dataset_id, EvalDataset.tenant_id == tenant_id
        )
    )
    dataset = result.scalar_one_or_none()
    if dataset is None:
        raise ValueError(f"Dataset {dataset_id} not found")
    return dataset


def _call_rag_endpoint(endpoint: str, question: str, contexts: list[str]) -> tuple[str, list[str]]:
    """POST to a RAG service and return (answer, retrieved_contexts).

    The endpoint must accept JSON body:
        {"question": str, "contexts": list[str]}
    and return JSON:
        {"answer": str, "retrieved_contexts": list[str]}
    """
    payload = {"question": question, "contexts": contexts}
    try:
        resp = httpx.post(endpoint, json=payload, timeout=30.0)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        # Fail the run: scoring an empty answer would produce meaningless numbers (F02-R-04).
        logger.error("rag_endpoint_call_failed", error_type=type(exc).__name__)
        raise
    return data.get("answer", ""), data.get("retrieved_contexts", contexts)


async def run_eval(
    session: AsyncSession,
    config: EvalRunConfig,
) -> EvalResult:
    """Execute a full eval run and persist the result.

    Args:
        session: Async SQLAlchemy session (caller must commit).
        config:  Run configuration.

    Returns:
        Unsaved EvalResult (caller must add + flush/commit).
    """
    dataset = await _load_dataset(session, config.dataset_id, tenant_id=config.tenant_id)
    questions: list[dict] = json.loads(dataset.questions_json)

    logger.info(
        "eval_run_started",
        dataset_id=str(config.dataset_id),
        question_count=len(questions),
        has_rag_endpoint=bool(config.rag_endpoint),
    )

    scorer = RAGASScorer(llm=config.llm)  # type: ignore[arg-type]
    detector = HallucinationDetector(llm=config.llm)

    scoring_inputs: list[QuestionScoringInput] = []
    for q in questions:
        question = q.get("question", "")
        ground_truth = q.get("ground_truth", "")
        relevant_contexts: list[str] = q.get("contexts", [])

        if config.rag_endpoint:
            answer, retrieved_contexts = _call_rag_endpoint(
                config.rag_endpoint, question, relevant_contexts
            )
        else:
            answer = q.get("answer", ground_truth)
            retrieved_contexts = q.get("retrieved_contexts", relevant_contexts)

        scoring_inputs.append(
            QuestionScoringInput(
                question=question,
                ground_truth=ground_truth,
                relevant_contexts=relevant_contexts,
                retrieved_contexts=retrieved_contexts,
                answer=answer,
            )
        )

    mean_scores, per_item = scorer.score_dataset(scoring_inputs)

    # Hallucination detection — check each answer
    hallucination_rates: list[float] = []
    for inp, item_detail in zip(scoring_inputs, per_item):
        rate, _details = detector.check_answer(inp.answer, inp.retrieved_contexts)
        hallucination_rates.append(rate)
        item_detail["hallucination_rate"] = rate

    avg_hallucination = (
        sum(hallucination_rates) / len(hallucination_rates)
        if hallucination_rates
        else 0.0
    )

    result = EvalResult(
        tenant_id=config.tenant_id,
        dataset_id=config.dataset_id,
        run_by=config.run_by,
        retrieval_precision=mean_scores.retrieval_precision,
        retrieval_recall=mean_scores.retrieval_recall,
        faithfulness=mean_scores.faithfulness,
        answer_relevance=mean_scores.answer_relevance,
        hallucination_rate=avg_hallucination,
        raw_results_json=json.dumps(per_item),
    )

    session.add(result)
    await session.flush()

    logger.info(
        "eval_run_completed",
        result_id=str(result.id),
        retrieval_precision=mean_scores.retrieval_precision,
        retrieval_recall=mean_scores.retrieval_recall,
        faithfulness=mean_scores.faithfulness,
        answer_relevance=mean_scores.answer_relevance,
        hallucination_rate=avg_hallucination,
    )
    return result
