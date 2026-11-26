"""EvalResult SQLAlchemy model.

Stores the output of a single eval run against a dataset. Captures all
RAGAS-style scores and the hallucination rate, plus a raw JSON blob of
per-question results for drill-down analysis.
"""

import uuid

from sqlalchemy import Float, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class EvalResult(TenantAwareBase):
    """The output of one eval run against an EvalDataset.

    Scores are in [0.0, 1.0]:
        - retrieval_precision: fraction of retrieved chunks that are relevant
        - retrieval_recall:    fraction of relevant chunks that were retrieved
        - faithfulness:        LLM-judged answer-to-context grounding
        - answer_relevance:    LLM-judged answer-to-question relevance
        - hallucination_rate:  fraction of answers that contain unsupported claims

    raw_results_json contains the per-question breakdown as a JSON string.
    """

    __tablename__ = "eval_results"

    dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    run_by: Mapped[str] = mapped_column(String(255), nullable=False)

    # Aggregate RAGAS scores (mean over all questions in the dataset)
    retrieval_precision: Mapped[float | None] = mapped_column(Float, nullable=True)
    retrieval_recall: Mapped[float | None] = mapped_column(Float, nullable=True)
    faithfulness: Mapped[float | None] = mapped_column(Float, nullable=True)
    answer_relevance: Mapped[float | None] = mapped_column(Float, nullable=True)
    hallucination_rate: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Per-question detail stored as a JSON string
    raw_results_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<EvalResult id={self.id} dataset_id={self.dataset_id} "
            f"tenant={self.tenant_id!r}>"
        )
