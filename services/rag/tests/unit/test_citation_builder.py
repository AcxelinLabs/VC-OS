import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from app.core.citation_builder import TEXT_PREVIEW_LENGTH, CitationBuilder
from app.models.document_chunk import DocumentChunk


def _make_chunk(**kwargs) -> MagicMock:
    """Helper to build a mock DocumentChunk with sensible defaults."""
    chunk = MagicMock(spec=DocumentChunk)
    chunk.id = kwargs.get("id", uuid.uuid4())
    chunk.document_id = kwargs.get("document_id", uuid.uuid4())
    chunk.tenant_id = kwargs.get("tenant_id", "tenant_abc")
    chunk.source_ref = kwargs.get("source_ref", "s3://bucket/doc.pdf")
    chunk.doc_type = kwargs.get("doc_type", "legal")
    chunk.page_number = kwargs.get("page_number", None)
    chunk.slide_number = kwargs.get("slide_number", None)
    chunk.sensitivity = kwargs.get("sensitivity", "confidential")
    chunk.text = kwargs.get("text", "This is the full text of the chunk.")
    chunk.chunk_type = kwargs.get("chunk_type", "section")
    chunk.chunk_index = kwargs.get("chunk_index", 0)
    chunk.created_at = kwargs.get("created_at", datetime.now(timezone.utc))
    return chunk


@pytest.fixture
def builder() -> CitationBuilder:
    return CitationBuilder()


# ---------------------------------------------------------------------------
# test_citation_includes_source_ref
# ---------------------------------------------------------------------------


def test_citation_includes_source_ref(builder):
    """Citation.source_ref should match the chunk's source_ref."""
    chunk = _make_chunk(source_ref="s3://mybucket/annual_report.pdf")
    citation = builder.build(chunk=chunk, relevance_score=0.85)
    assert citation.source_ref == "s3://mybucket/annual_report.pdf"


# ---------------------------------------------------------------------------
# test_citation_text_preview_truncated_at_150_chars
# ---------------------------------------------------------------------------


def test_citation_text_preview_truncated_at_150_chars(builder):
    """text_preview should be at most TEXT_PREVIEW_LENGTH (150) characters."""
    long_text = "x" * 300
    chunk = _make_chunk(text=long_text)
    citation = builder.build(chunk=chunk, relevance_score=0.5)
    assert len(citation.text_preview) == TEXT_PREVIEW_LENGTH
    assert citation.text_preview == long_text[:TEXT_PREVIEW_LENGTH]


def test_citation_text_preview_not_truncated_when_short(builder):
    """If text is shorter than 150 chars, text_preview should equal the full text."""
    short_text = "Short text."
    chunk = _make_chunk(text=short_text)
    citation = builder.build(chunk=chunk, relevance_score=0.5)
    assert citation.text_preview == short_text


# ---------------------------------------------------------------------------
# test_citation_includes_slide_number_when_available
# ---------------------------------------------------------------------------


def test_citation_includes_slide_number_when_available(builder):
    """Citation.slide_number should reflect the chunk's slide_number."""
    chunk = _make_chunk(slide_number=7, doc_type="pitch_deck")
    citation = builder.build(chunk=chunk, relevance_score=0.9)
    assert citation.slide_number == 7


# ---------------------------------------------------------------------------
# test_citation_page_number_none_when_not_set
# ---------------------------------------------------------------------------


def test_citation_page_number_none_when_not_set(builder):
    """Citation.page_number should be None when the chunk has no page number."""
    chunk = _make_chunk(page_number=None)
    citation = builder.build(chunk=chunk, relevance_score=0.7)
    assert citation.page_number is None


def test_citation_page_number_set_when_available(builder):
    """Citation.page_number should match the chunk's page_number."""
    chunk = _make_chunk(page_number=42)
    citation = builder.build(chunk=chunk, relevance_score=0.7)
    assert citation.page_number == 42


# ---------------------------------------------------------------------------
# Additional coverage tests
# ---------------------------------------------------------------------------


def test_citation_chunk_id_matches_chunk(builder):
    """Citation.chunk_id should be the string form of chunk.id."""
    chunk_id = uuid.uuid4()
    chunk = _make_chunk(id=chunk_id)
    citation = builder.build(chunk=chunk, relevance_score=0.6)
    assert citation.chunk_id == str(chunk_id)


def test_citation_document_id_matches_chunk(builder):
    """Citation.document_id should be the string form of chunk.document_id."""
    doc_id = uuid.uuid4()
    chunk = _make_chunk(document_id=doc_id)
    citation = builder.build(chunk=chunk, relevance_score=0.6)
    assert citation.document_id == str(doc_id)


def test_citation_relevance_score_matches_input(builder):
    """Citation.relevance_score should equal the provided score."""
    chunk = _make_chunk()
    citation = builder.build(chunk=chunk, relevance_score=0.1234)
    assert abs(citation.relevance_score - 0.1234) < 1e-9


def test_citation_doc_type_matches_chunk(builder):
    """Citation.doc_type should reflect the chunk's doc_type."""
    chunk = _make_chunk(doc_type="financial")
    citation = builder.build(chunk=chunk, relevance_score=0.5)
    assert citation.doc_type == "financial"
