
from app.core.chunkers.paragraph_chunker import ParagraphChunker
from app.core.chunkers.section_chunker import SectionChunker
from app.core.chunkers.slide_chunker import SlideChunker
from app.core.chunkers.table_chunker import TableChunker


# ---------------------------------------------------------------------------
# SlideChunker tests
# ---------------------------------------------------------------------------


def test_slide_chunker_one_chunk_per_slide():
    """Three slides should produce exactly three ChunkResults."""
    slides = [
        {"slide_number": 1, "title": "Introduction", "text": "Welcome to our company."},
        {"slide_number": 2, "title": "Problem", "text": "The market is broken."},
        {"slide_number": 3, "title": "Solution", "text": "We fix it with AI."},
    ]
    chunker = SlideChunker()
    results = chunker.chunk(slides)
    assert len(results) == 3


def test_slide_chunker_includes_title_in_text():
    """Each ChunkResult.text should contain the [Slide N] marker and the title."""
    slides = [
        {"slide_number": 1, "title": "Market Opportunity", "text": "TAM is $10B."},
    ]
    chunker = SlideChunker()
    results = chunker.chunk(slides)
    assert len(results) == 1
    assert "[Slide 1]" in results[0].text
    assert "Market Opportunity" in results[0].text


def test_slide_chunker_chunk_type_is_slide():
    """All chunks produced by SlideChunker should have chunk_type == 'slide'."""
    slides = [{"slide_number": 1, "title": "T", "text": "B"}]
    chunker = SlideChunker()
    results = chunker.chunk(slides)
    assert results[0].chunk_type == "slide"


def test_slide_chunker_metadata_has_slide_number():
    """Metadata should include slide_number and title."""
    slides = [{"slide_number": 5, "title": "Financials", "text": "Revenue grew 3x."}]
    chunker = SlideChunker()
    results = chunker.chunk(slides)
    assert results[0].metadata["slide_number"] == 5
    assert results[0].metadata["title"] == "Financials"


def test_slide_chunker_empty_input():
    """Empty input should return an empty list."""
    chunker = SlideChunker()
    results = chunker.chunk([])
    assert results == []


# ---------------------------------------------------------------------------
# TableChunker tests
# ---------------------------------------------------------------------------


def test_table_chunker_converts_to_markdown():
    """Table cells should appear as pipe-separated markdown."""
    tables = [
        [["Name", "Revenue"], ["Acme", "$1M"], ["Beta", "$2M"]],
    ]
    chunker = TableChunker()
    results = chunker.chunk(tables)
    assert len(results) == 1
    text = results[0].text
    # Should contain pipe-separated content
    assert "|" in text
    assert "Name" in text
    assert "Revenue" in text
    assert "Acme" in text


def test_table_chunker_one_chunk_per_table():
    """Two tables should produce exactly two ChunkResults."""
    tables = [
        [["A", "B"], ["1", "2"]],
        [["X", "Y", "Z"], ["a", "b", "c"]],
    ]
    chunker = TableChunker()
    results = chunker.chunk(tables)
    assert len(results) == 2


def test_table_chunker_metadata_has_row_and_col_counts():
    """Metadata should record row_count and col_count."""
    tables = [[["H1", "H2", "H3"], ["r1c1", "r1c2", "r1c3"]]]
    chunker = TableChunker()
    results = chunker.chunk(tables)
    assert results[0].metadata["row_count"] == 2
    assert results[0].metadata["col_count"] == 3


def test_table_chunker_separator_row_in_markdown():
    """Markdown output should include a separator row (---) after the header."""
    tables = [[["Header"], ["Value"]]]
    chunker = TableChunker()
    results = chunker.chunk(tables)
    assert "---" in results[0].text


def test_table_chunker_chunk_type_is_table():
    """All chunks from TableChunker should have chunk_type == 'table'."""
    tables = [[["A"], ["1"]]]
    chunker = TableChunker()
    results = chunker.chunk(tables)
    assert results[0].chunk_type == "table"


# ---------------------------------------------------------------------------
# SectionChunker tests
# ---------------------------------------------------------------------------


def test_section_chunker_splits_by_all_caps_heading():
    """ALL CAPS lines should start new sections."""
    text = "INTRODUCTION\nThis is the intro.\n\nMETHODOLOGY\nThis is the method."
    chunker = SectionChunker()
    results = chunker.chunk(text)
    assert len(results) >= 2
    headings = [r.metadata["section_title"] for r in results]
    assert "INTRODUCTION" in headings
    assert "METHODOLOGY" in headings


def test_section_chunker_splits_by_markdown_heading():
    """Lines starting with ## should start new sections."""
    text = "## Overview\nSome content here.\n\n## Details\nMore content."
    chunker = SectionChunker()
    results = chunker.chunk(text)
    assert len(results) >= 2


def test_section_chunker_splits_by_colon_heading():
    """Short lines ending with : should be detected as headings."""
    text = "Background:\nThis is the background section.\n\nConclusion:\nFinal thoughts."
    chunker = SectionChunker()
    results = chunker.chunk(text)
    assert len(results) >= 2


def test_section_chunker_max_words_respected():
    """A section exceeding 750 words should be split into multiple chunks."""
    # Generate a long section: 800 words
    long_paragraph = " ".join(["word"] * 400)
    text = f"LONG SECTION\n{long_paragraph}\n\n{long_paragraph}"
    chunker = SectionChunker()
    results = chunker.chunk(text)
    # The long section should have been split into more than one chunk
    assert len(results) >= 2
    for result in results:
        word_count = len(result.text.split())
        assert word_count <= 800  # generous bound including heading


def test_section_chunker_chunk_type_is_section():
    """All chunks from SectionChunker should have chunk_type == 'section'."""
    text = "INTRO\nSome text here."
    chunker = SectionChunker()
    results = chunker.chunk(text)
    for r in results:
        assert r.chunk_type == "section"


# ---------------------------------------------------------------------------
# ParagraphChunker tests
# ---------------------------------------------------------------------------


def test_paragraph_chunker_splits_on_double_newline():
    """Double newlines should split the text into separate paragraphs."""
    text = "First paragraph here.\n\nSecond paragraph here.\n\nThird paragraph here."
    chunker = ParagraphChunker()
    results = chunker.chunk(text)
    assert len(results) == 3


def test_paragraph_chunker_adds_overlap():
    """Consecutive chunks should share text from the end of the previous chunk."""
    text = (
        "This is the first sentence. This is the second sentence. "
        "This is the third sentence.\n\n"
        "This is the start of the next paragraph. And it continues."
    )
    chunker = ParagraphChunker()
    results = chunker.chunk(text)
    assert len(results) >= 2
    # The second chunk should contain some text from the first paragraph
    # (last 2 sentences prepended as overlap)
    first_sentences = "second sentence"  # partial text from paragraph 1
    assert first_sentences in results[1].text


def test_paragraph_chunker_max_words_respected():
    """No chunk should exceed MAX_WORDS (375) words."""
    # Create a single paragraph well over 375 words
    long_text = " ".join(["wordtoken"] * 800)
    chunker = ParagraphChunker()
    results = chunker.chunk(long_text)
    assert len(results) >= 2
    for result in results:
        # Chunks may be slightly over due to overlap, but should be reasonable
        word_count = len(result.text.split())
        assert word_count <= 500  # 375 + some overlap


def test_paragraph_chunker_overlap_is_capped_for_unpunctuated_text():
    """SYS-T17: text without sentence punctuation must not double chunk size via overlap."""
    from app.core.chunkers.paragraph_chunker import MAX_OVERLAP_WORDS, MAX_WORDS

    results = ParagraphChunker().chunk(" ".join(["cell"] * 1200))
    assert len(results) >= 3
    assert all(len(r.text.split()) <= MAX_WORDS + MAX_OVERLAP_WORDS for r in results)


def test_paragraph_chunker_keeps_two_sentence_overlap_for_normal_text():
    """Short sentences still overlap by the last two sentences (behaviour unchanged)."""
    para_a = " ".join(f"Sentence a{i} ends here." for i in range(100))  # 400 words
    results = ParagraphChunker().chunk(para_a + "\n\nNext paragraph starts.")
    assert results[-1].text == "Sentence a98 ends here. Sentence a99 ends here. Next paragraph starts."


def test_paragraph_chunker_chunk_type_is_paragraph():
    """All chunks from ParagraphChunker should have chunk_type == 'paragraph'."""
    text = "First paragraph.\n\nSecond paragraph."
    chunker = ParagraphChunker()
    results = chunker.chunk(text)
    for r in results:
        assert r.chunk_type == "paragraph"


def test_paragraph_chunker_empty_input():
    """Empty string should return an empty list."""
    chunker = ParagraphChunker()
    results = chunker.chunk("")
    assert results == []


def test_paragraph_chunker_metadata_has_paragraph_index():
    """Metadata should include a paragraph_index."""
    text = "First.\n\nSecond.\n\nThird."
    chunker = ParagraphChunker()
    results = chunker.chunk(text)
    for i, r in enumerate(results):
        assert r.metadata["paragraph_index"] == i
