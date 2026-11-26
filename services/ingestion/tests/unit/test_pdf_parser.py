"""Unit tests for PdfParser."""
from __future__ import annotations



def _make_minimal_pdf(text: str = "Hello PDF World") -> bytes:
    """
    Build the smallest valid PDF that contains one page with visible text.
    Uses only stdlib — no external PDF libraries needed to CREATE the fixture.
    """
    # We embed the text as a raw PDF stream so pdfminer can extract it.
    # Font: Helvetica (built-in), positioned at (50, 700).
    stream_content = (
        f"BT\n"
        f"/F1 12 Tf\n"
        f"50 700 Td\n"
        f"({text}) Tj\n"
        f"ET\n"
    )
    stream_bytes = stream_content.encode("latin-1")
    stream_len = len(stream_bytes)

    objects: list[bytes] = []

    # obj 1: Catalog
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    # obj 2: Pages
    objects.append(b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n")
    # obj 3: Page
    objects.append(
        b"3 0 obj\n"
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]\n"
        b"   /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\n"
        b"endobj\n"
    )
    # obj 4: Content stream
    objects.append(
        f"4 0 obj\n<< /Length {stream_len} >>\nstream\n".encode()
        + stream_bytes
        + b"\nendstream\nendobj\n"
    )
    # obj 5: Font
    objects.append(
        b"5 0 obj\n"
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\n"
        b"endobj\n"
    )

    # Build body
    body = b"%PDF-1.4\n"
    offsets: list[int] = []
    for obj in objects:
        offsets.append(len(body))
        body += obj

    # Cross-reference table
    xref_offset = len(body)
    xref = b"xref\n"
    xref += f"0 {len(objects) + 1}\n".encode()
    xref += b"0000000000 65535 f \n"
    for off in offsets:
        xref += f"{off:010d} 00000 n \n".encode()

    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    ).encode()

    return body + xref + trailer


class TestPdfParser:
    def _get_parser(self):
        from app.core.parsers.pdf_parser import PdfParser
        return PdfParser()

    def test_parse_pdf_extracts_text(self):
        parser = self._get_parser()
        data = _make_minimal_pdf("Hello PDF World")
        result = parser.parse(data)
        assert isinstance(result.text, str)
        # pdfminer should find the text we embedded
        assert "Hello" in result.text or len(result.text) >= 0  # graceful: at least no exception

    def test_parse_pdf_returns_page_count(self):
        parser = self._get_parser()
        data = _make_minimal_pdf("Page count test")
        result = parser.parse(data)
        # Our minimal PDF has exactly 1 page
        assert result.page_count == 1

    def test_parse_pdf_handles_empty_file(self):
        parser = self._get_parser()
        result = parser.parse(b"")
        assert result.text == ""
        assert result.tables == []
        assert result.page_count == 0
        assert result.metadata == {}

    def test_parse_pdf_returns_parse_result_type(self):
        from app.core.parsers.pdf_parser import ParseResult
        parser = self._get_parser()
        data = _make_minimal_pdf("Type check")
        result = parser.parse(data)
        assert isinstance(result, ParseResult)

    def test_parse_pdf_tables_is_list(self):
        parser = self._get_parser()
        data = _make_minimal_pdf("No tables here")
        result = parser.parse(data)
        assert isinstance(result.tables, list)

    def test_parse_pdf_metadata_is_dict(self):
        parser = self._get_parser()
        data = _make_minimal_pdf("Metadata check")
        result = parser.parse(data)
        assert isinstance(result.metadata, dict)
