"""MetricRecord SQLAlchemy model.

Records a single observability event emitted by any VC-OS service.
Covers LLM token costs, latency measurements, and quality signals so
the Eval service can build a cross-service cost/latency/quality dashboard.
"""

from sqlalchemy import Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import TenantAwareBase


class MetricRecord(TenantAwareBase):
    """One observability data point emitted by a VC-OS workflow.

    Fields:
        service_name:   e.g. "deal-sourcing", "portfolio", "iam"
        workflow_type:  e.g. "memo_draft", "risk_review", "extraction"
        workflow_id:    opaque ID of the specific workflow instance
        metric_name:    e.g. "llm_call", "retrieval", "total_latency"
        metric_value:   numeric value (cost in USD, latency in ms, score)
        tokens_in:      prompt token count (nullable for non-LLM metrics)
        tokens_out:     completion token count (nullable for non-LLM metrics)
        latency_ms:     wall-clock time in milliseconds
        model_name:     e.g. "claude-sonnet-4-6", "llama3.2"
    """

    __tablename__ = "metric_records"

    service_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    workflow_type: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    workflow_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    metric_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    tokens_in: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tokens_out: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(128), nullable=True)

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<MetricRecord id={self.id} service={self.service_name!r} "
            f"metric={self.metric_name!r} value={self.metric_value}>"
        )
