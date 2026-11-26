from sqlalchemy import Column, String, Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from shared.models.base import TenantAwareBase


class IngestionJob(TenantAwareBase):
    __tablename__ = "ingestion_jobs"

    connector_id = Column(
        UUID(as_uuid=True),
        ForeignKey("connectors.id", ondelete="SET NULL"),
        nullable=True,
    )
    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("raw_documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    status = Column(String(32), nullable=False, default="pending")
    error = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    connector = relationship(
        "Connector",
        back_populates="ingestion_jobs",
        foreign_keys=[connector_id],
    )
    document = relationship(
        "RawDocument",
        back_populates="ingestion_jobs",
        foreign_keys=[document_id],
    )

    def __repr__(self) -> str:
        return f"<IngestionJob id={self.id} status={self.status}>"
