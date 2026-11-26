from dataclasses import dataclass
from typing import Optional

from app.models.document_chunk import DocumentChunk

TEXT_PREVIEW_LENGTH = 150


@dataclass
class Citation:
    """Structured citation linking a retrieved chunk back to its source document."""

    chunk_id: str
    document_id: str
    source_ref: str
    doc_type: str
    page_number: Optional[int]
    slide_number: Optional[int]
    text_preview: str  # first 150 characters of the chunk text
    relevance_score: float


class CitationBuilder:
    """Builds Citation objects from DocumentChunk ORM instances and retrieval scores."""

    def build(
        self,
        chunk: DocumentChunk,
        relevance_score: float,
    ) -> Citation:
        """Create a Citation from a DocumentChunk and its relevance score.

        Args:
            chunk: The DocumentChunk ORM object.
            relevance_score: Score from the retrieval/reranking pipeline.

        Returns:
            A Citation dataclass instance with source attribution info.
        """
        return Citation(
            chunk_id=str(chunk.id),
            document_id=str(chunk.document_id),
            source_ref=chunk.source_ref,
            doc_type=chunk.doc_type,
            page_number=chunk.page_number,
            slide_number=chunk.slide_number,
            text_preview=chunk.text[:TEXT_PREVIEW_LENGTH],
            relevance_score=relevance_score,
        )
