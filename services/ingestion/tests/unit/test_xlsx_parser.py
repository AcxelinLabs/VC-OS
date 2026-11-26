"""Unit tests for XlsxParser."""
from __future__ import annotations

import io


def _make_xlsx_bytes(sheets: dict[str, list[list]] | None = None) -> bytes:
    """Create an XLSX file in memory using openpyxl."""
    import openpyxl

    wb = openpyxl.Workbook()
    # Remove default sheet
    wb.remove(wb.active)

    for sheet_name, rows in (sheets or {"Sheet1": [["A", "B"], ["1", "2"]]}).items():
        ws = wb.create_sheet(title=sheet_name)
        for row in rows:
            ws.append(row)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class TestXlsxParser:
    def _get_parser(self):
        from app.core.parsers.xlsx_parser import XlsxParser
        return XlsxParser()

    def test_parse_xlsx_extracts_rows(self):
        data = _make_xlsx_bytes({"Data": [["Name", "Value"], ["Revenue", "1000000"], ["Costs", "500000"]]})
        parser = self._get_parser()
        result = parser.parse(data)
        assert "Name" in result.text
        assert "Revenue" in result.text
        assert "1000000" in result.text

    def test_parse_xlsx_multiple_sheets(self):
        data = _make_xlsx_bytes({
            "Sheet1": [["Col1", "Col2"], ["A", "B"]],
            "Sheet2": [["X", "Y", "Z"], ["1", "2", "3"]],
        })
        parser = self._get_parser()
        result = parser.parse(data)
        assert "Sheet1" in result.sheets
        assert "Sheet2" in result.sheets
        assert len(result.sheets) == 2

    def test_parse_xlsx_sheet_row_count(self):
        rows = [["H1", "H2"]] + [[str(i), str(i * 2)] for i in range(10)]
        data = _make_xlsx_bytes({"Numbers": rows})
        parser = self._get_parser()
        result = parser.parse(data)
        assert len(result.sheets["Numbers"]) == 11  # header + 10 rows

    def test_parse_xlsx_empty_bytes(self):
        parser = self._get_parser()
        result = parser.parse(b"")
        assert result.text == ""
        assert result.sheets == {}

    def test_parse_xlsx_returns_correct_type(self):
        from app.core.parsers.xlsx_parser import XlsxParseResult
        data = _make_xlsx_bytes()
        parser = self._get_parser()
        result = parser.parse(data)
        assert isinstance(result, XlsxParseResult)

    def test_parse_xlsx_text_contains_sheet_header(self):
        data = _make_xlsx_bytes({"FinancialModel": [["ARR", "MRR"]]})
        parser = self._get_parser()
        result = parser.parse(data)
        assert "=== Sheet: FinancialModel ===" in result.text
