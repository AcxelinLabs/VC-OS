"""EvalDataset SQLAlchemy model.

Stores a golden Q&A dataset uploaded by a tenant. Each dataset contains
a list of questions with ground truth answers and context chunks used to
evaluate retrieval quality.
"""

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class EvalDataset(TenantAwareBase):
    """A named collection of golden Q&A items for running eval jobs.

    questions_json is a JSON-encoded list of objects, each with the shape:
        {
            "question": str,
            "ground_truth": str,
            "contexts": list[str]   # relevant source chunks
        }
    """

    __tablename__ = "eval_datasets"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Stored as a JSON string; use json.loads / json.dumps at the app layer
    questions_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<EvalDataset id={self.id} name={self.name!r} tenant={self.tenant_id!r}>"
