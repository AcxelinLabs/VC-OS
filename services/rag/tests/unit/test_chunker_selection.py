"""F27-T02/T03: chunker selection uses the shared vocabulary and only gives structured
chunkers structured input."""

import pytest

from shared.documents.types import DocType

from app.core.chunkers.paragraph_chunker import ParagraphChunker
from app.core.chunkers.section_chunker import SectionChunker
from app.core.chunkers.slide_chunker import SlideChunker
from app.core.chunkers.table_chunker import TableChunker
from app.core.rag_service import _CHUNKER_MAP, select_chunking

TABLES = [[["Metric", "2025"], ["ARR", "1.2M"]]]
SLIDES = [{"slide_number": 1, "title": "Problem", "text": "Founders lack feedback", "notes": "Pause here"}]


def test_financial_model_with_tables_uses_table_chunker():
    chunker, content = select_chunking("financial_model", {"tables": TABLES, "text": "x"})
    assert isinstance(chunker, TableChunker) and content == TABLES


def test_legacy_financial_alias_still_uses_table_chunker():
    chunker, _ = select_chunking("financial", {"tables": TABLES})
    assert isinstance(chunker, TableChunker)


def test_pitch_deck_with_slides_uses_slide_chunker():
    chunker, content = select_chunking(DocType.PITCH_DECK, {"slides": SLIDES})
    assert isinstance(chunker, SlideChunker) and content == SLIDES


@pytest.mark.parametrize("doc_type", ["financial_model", "pitch_deck"])
def test_structured_type_without_structure_falls_back_to_paragraphs(doc_type):
    """Previously the raw text string went to the slide/table chunker (char-by-char)."""
    chunker, content = select_chunking(doc_type, {"text": "Plain text only."})
    assert isinstance(chunker, ParagraphChunker)
    assert content == "Plain text only."
    assert chunker.chunk(content)[0].text == "Plain text only."


@pytest.mark.parametrize("doc_type", ["legal", "memo", "report"])
def test_text_types_use_section_chunker(doc_type):
    chunker, _ = select_chunking(doc_type, {"text": "# Heading\nBody"})
    assert isinstance(chunker, SectionChunker)


@pytest.mark.parametrize("doc_type", ["email", "document", "unknown", None])
def test_other_types_use_paragraph_chunker(doc_type):
    chunker, _ = select_chunking(doc_type, {"text": "Body"})
    assert isinstance(chunker, ParagraphChunker)


def test_chunker_map_keys_are_shared_doc_types():
    assert all(isinstance(key, DocType) for key in _CHUNKER_MAP)


def test_slide_chunk_includes_speaker_notes():
    chunk = SlideChunker().chunk(SLIDES)[0]
    assert "Founders lack feedback" in chunk.text
    assert "[Speaker notes] Pause here" in chunk.text
    assert chunk.metadata["slide_number"] == 1


def test_table_chunk_metadata_uses_shared_type():
    chunk = TableChunker().chunk(TABLES)[0]
    assert chunk.metadata["doc_type"] == "financial_model"
