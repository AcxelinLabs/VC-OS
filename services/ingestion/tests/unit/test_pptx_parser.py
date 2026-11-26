"""Unit tests for PptxParser."""
from __future__ import annotations

import io


def _make_pptx_bytes(slides: list[dict] | None = None) -> bytes:
    """
    Create a PPTX file in memory using python-pptx.
    Each slide dict: {"title": str, "body": list[str]}
    """
    from pptx import Presentation

    prs = Presentation()
    slide_layout = prs.slide_layouts[1]  # Title and Content layout

    for slide_def in (slides or [{"title": "Default Slide", "body": ["Content here"]}]):
        slide = prs.slides.add_slide(slide_layout)
        title_shape = slide.shapes.title
        if title_shape:
            title_shape.text = slide_def.get("title", "")
        body_placeholder = slide.placeholders[1]
        tf = body_placeholder.text_frame
        tf.clear()
        for line in slide_def.get("body", []):
            p = tf.add_paragraph()
            p.text = line

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


class TestPptxParser:
    def _get_parser(self):
        from app.core.parsers.pptx_parser import PptxParser
        return PptxParser()

    def test_parse_pptx_extracts_slide_text(self):
        data = _make_pptx_bytes([
            {"title": "Introduction", "body": ["We are building the future", "Series A: $10M"]},
        ])
        parser = self._get_parser()
        result = parser.parse(data)
        assert "Introduction" in result.text or len(result.slides) > 0
        # The body text should appear somewhere
        combined = result.text + " ".join(s.text for s in result.slides)
        assert "Series A" in combined or "future" in combined

    def test_parse_pptx_per_slide_metadata(self):
        data = _make_pptx_bytes([
            {"title": "Slide One", "body": ["Point A"]},
            {"title": "Slide Two", "body": ["Point B"]},
            {"title": "Slide Three", "body": ["Point C"]},
        ])
        parser = self._get_parser()
        result = parser.parse(data)
        assert len(result.slides) == 3
        assert result.slides[0].slide_number == 1
        assert result.slides[1].slide_number == 2
        assert result.slides[2].slide_number == 3

    def test_parse_pptx_slide_titles(self):
        data = _make_pptx_bytes([
            {"title": "Executive Summary", "body": ["Revenue: $1M"]},
            {"title": "Market Opportunity", "body": ["TAM: $50B"]},
        ])
        parser = self._get_parser()
        result = parser.parse(data)
        titles = [s.title for s in result.slides]
        assert "Executive Summary" in titles
        assert "Market Opportunity" in titles

    def test_parse_pptx_empty_bytes(self):
        parser = self._get_parser()
        result = parser.parse(b"")
        assert result.slides == []
        assert result.text == ""

    def test_parse_pptx_metadata_slide_count(self):
        data = _make_pptx_bytes([
            {"title": "S1", "body": []},
            {"title": "S2", "body": []},
        ])
        parser = self._get_parser()
        result = parser.parse(data)
        assert result.metadata.get("slide_count") == 2

    def test_parse_pptx_returns_correct_type(self):
        from app.core.parsers.pptx_parser import PptxParseResult
        data = _make_pptx_bytes()
        parser = self._get_parser()
        result = parser.parse(data)
        assert isinstance(result, PptxParseResult)
