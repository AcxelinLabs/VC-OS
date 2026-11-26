"""SQLAlchemy ORM models for the Entity Resolution service."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from shared.models.base import TenantAwareBase


class CanonicalEntity(TenantAwareBase):
    """A deduplicated, canonical representation of a named entity.

    Multiple raw mentions from documents are resolved into a single
    CanonicalEntity.  Entities may be merged together (soft-merge) via
    merged_into_id.
    """

    __tablename__ = "canonical_entities"

    # Entity classification
    entity_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="startup|founder|investor|round|sector|product|competitor",
    )
    canonical_name: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)

    # De-duplication data
    aliases: Mapped[list[Any]] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict, server_default="{}"
    )

    # Resolution quality
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="active",
        comment="active|unresolved|merged_into",
    )

    # Soft-merge: when this entity is merged into another, record the target.
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("canonical_entities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Neo4j graph node reference
    neo4j_node_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Relationships
    mentions: Mapped[list["EntityMention"]] = relationship(
        "EntityMention",
        back_populates="entity",
        cascade="all, delete-orphan",
        lazy="select",
    )
    merged_into: Mapped["CanonicalEntity | None"] = relationship(
        "CanonicalEntity",
        remote_side="CanonicalEntity.id",
        foreign_keys=[merged_into_id],
        lazy="select",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<CanonicalEntity id={self.id} type={self.entity_type} "
            f"name={self.canonical_name!r} status={self.status}>"
        )


class EntityMention(TenantAwareBase):
    """A single occurrence of a named entity within a source document.

    Many EntityMentions may map to the same CanonicalEntity after resolution.
    """

    __tablename__ = "entity_mentions"

    # Foreign key to the resolved canonical entity
    entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("canonical_entities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Source document reference (belongs to the ingestion service)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )

    # Raw extraction data
    raw_name: Mapped[str] = mapped_column(String(512), nullable=False)
    context_snippet: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    position_in_doc: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Relationship back to the canonical entity
    entity: Mapped["CanonicalEntity"] = relationship(
        "CanonicalEntity",
        back_populates="mentions",
        lazy="select",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<EntityMention id={self.id} entity_id={self.entity_id} "
            f"raw_name={self.raw_name!r}>"
        )
