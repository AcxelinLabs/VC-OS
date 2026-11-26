from dataclasses import dataclass, field
from typing import Any


@dataclass
class ChunkResult:
    """Represents a single text chunk produced by a chunker."""

    text: str
    chunk_type: str
    metadata: dict = field(default_factory=dict)
    chunk_index: int = 0


class BaseChunker:
    """Abstract base class for all document chunkers."""

    def chunk(self, content: Any, doc_type: str = "") -> list[ChunkResult]:
        """Chunk the given content into a list of ChunkResult objects.

        Args:
            content: Raw content to chunk (type depends on chunker subclass).
            doc_type: Optional document type hint.

        Returns:
            List of ChunkResult objects with text, type, and metadata.
        """
        raise NotImplementedError
