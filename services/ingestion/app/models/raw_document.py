from sqlalchemy import JSON, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from shared.models.base import TenantAwareBase


class RawDocument(TenantAwareBase):
    __tablename__ = "raw_documents"

    source_type = Column(String(64), nullable=False)
    source_ref = Column(String(512), nullable=False)
    s3_key = Column(String(1024), nullable=False)
    file_type = Column(String(32), nullable=False)
    parsed_text = Column(Text, nullable=True)
    metadata_json = Column(JSON, nullable=True)
    content_hash = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False, default="pending")
    error = Column(Text, nullable=True)

    # F27-T01: classification + structure, read by the RAG consumer. Before this the
    # consumer selected doc_type/sensitivity, which did not exist, and every Kafka-driven
    # indexing failed with `column "doc_type" does not exist`.
    doc_type = Column(String(32), nullable=False, server_default=text("'document'"), default="document")
    doc_type_confidence = Column(Float, nullable=True)
    classifier_version = Column(String(32), nullable=True)
    sensitivity = Column(
        String(32), nullable=False, server_default=text("'confidential'"), default="confidential"
    )
    # Parser structure for structure-aware chunkers (F27-T03):
    # {"slides": [{slide_number, title, text, notes}], "tables": [[[cell, ...], ...], ...],
    #  "table_sources": [sheet name or page], "page_count": int}
    # none_as_null: None is SQL NULL, not the JSON value 'null' (fixed 2026-11-19, F02-T05)
    structure_json = Column(JSON(none_as_null=True), nullable=True)

    # F02-T05 / NR-07: C4 quarantine. While status == "quarantined", parsed_text and
    # structure_json are NULL (nothing to index or send to a model); reasons are codes + counts.
    quarantine_reasons_json = Column(JSON(none_as_null=True), nullable=True)
    quarantined_at = Column(DateTime(timezone=True), nullable=True)
    quarantine_decision = Column(String(32), nullable=True)      # released_masked | kept
    quarantine_decided_by = Column(String(255), nullable=True)
    quarantine_decided_at = Column(DateTime(timezone=True), nullable=True)

    # F02-T06 / NR-03: hidden text the parser found (counts + injection codes, never the text):
    # {"hidden_text": {kind: n}, "hidden_text_removed": bool, "hidden_injection": {code: n}}
    content_flags_json = Column(JSON(none_as_null=True), nullable=True)

    # F30-T14 / NR-21: versions. A change to a document is a NEW document row that names the one it
    # replaces; the old row is never edited (startup workspaces: enforced by a DB trigger too).
    version_number = Column(Integer, nullable=False, server_default=text("1"), default=1)
    version_root_id = Column(UUID(as_uuid=True), nullable=True)        # first version (NULL on itself)
    previous_version_id = Column(UUID(as_uuid=True), ForeignKey("raw_documents.id", ondelete="SET NULL"),
                                 nullable=True)

    ingestion_jobs = relationship(
        "IngestionJob",
        back_populates="document",
        foreign_keys="IngestionJob.document_id",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "content_hash", name="uq_tenant_content_hash"),
    )

    def __repr__(self) -> str:
        return f"<RawDocument id={self.id} status={self.status} file_type={self.file_type}>"
