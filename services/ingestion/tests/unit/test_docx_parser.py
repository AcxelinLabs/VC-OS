"""Unit tests for DocxParser."""
from __future__ import annotations

import io


def _make_docx_bytes(paragraphs: list[str] | None = None, tables: list[list[list[str]]] | None = None) -> bytes:
    """Create a DOCX file in memory using python-docx."""
    from docx import Document

    doc = Document()
    for para in (paragraphs or []):
        doc.add_paragraph(para)

    for table_data in (tables or []):
        if not table_data:
            continue
        num_cols = max(len(row) for row in table_data)
        tbl = doc.add_table(rows=len(table_data), cols=num_cols)
        for r_idx, row_data in enumerate(table_data):
            for c_idx, cell_text in enumerate(row_data):
                tbl.cell(r_idx, c_idx).text = cell_text

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


class TestDocxParser:
    def _get_parser(self):
        from app.core.parsers.docx_parser import DocxParser
        return DocxParser()

    def test_parse_docx_extracts_paragraphs(self):
        data = _make_docx_bytes(paragraphs=["First paragraph", "Second paragraph", "Third paragraph"])
        parser = self._get_parser()
        result = parser.parse(data)
        assert "First paragraph" in result.text
        assert "Second paragraph" in result.text
        assert "Third paragraph" in result.text

    def test_parse_docx_extracts_tables(self):
        table_data = [
            ["Company", "Revenue", "Year"],
            ["Acme Corp", "1000000", "2024"],
            ["Beta Inc", "500000", "2024"],
        ]
        data = _make_docx_bytes(tables=[table_data])
        parser = self._get_parser()
        result = parser.parse(data)
        assert len(result.tables) == 1
        # First row should contain the headers
        first_row = result.tables[0][0]
        assert "Company" in first_row
        assert "Revenue" in first_row

    def test_parse_docx_empty_file(self):
        parser = self._get_parser()
        result = parser.parse(b"")
        assert result.text == ""
        assert result.tables == []

    def test_parse_docx_returns_correct_type(self):
        from app.core.parsers.docx_parser import DocxParseResult
        data = _make_docx_bytes(paragraphs=["Hello"])
        parser = self._get_parser()
        result = parser.parse(data)
        assert isinstance(result, DocxParseResult)

    def test_parse_docx_metadata_dict(self):
        data = _make_docx_bytes(paragraphs=["Metadata test"])
        parser = self._get_parser()
        result = parser.parse(data)
        assert isinstance(result.metadata, dict)

    def test_parse_docx_multiple_tables(self):
        t1 = [["A", "B"], ["1", "2"]]
        t2 = [["X", "Y", "Z"], ["7", "8", "9"]]
        data = _make_docx_bytes(tables=[t1, t2])
        parser = self._get_parser()
        result = parser.parse(data)
        assert len(result.tables) == 2
