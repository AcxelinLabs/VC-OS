"""XLSX parser using openpyxl.

Hidden content (F02-T06 / NR-03): hidden or very-hidden sheets, hidden rows and columns, and
cells whose font is under 2 pt or has no contrast with the cell fill (white when unfilled) are
REPORTED but KEPT in the text (``hidden.removed = False``): spreadsheets routinely hide real
calculation data (grouped rows, helper sheets), so dropping it would corrupt financial
extraction. The document is routed to human review and the injection scan still applies.
Theme/indexed colours are not resolved and are treated as visible.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field

from shared.utils.logging import get_logger

from app.core.parsers.hidden_text import TINY_FONT_PT, HiddenText, invisible_on, normalize_rgb

logger = get_logger(__name__)


@dataclass
class XlsxParseResult:
    text: str = ""
    sheets: dict[str, list[list[str]]] = field(default_factory=dict)
    # F02-T06: hidden sheets/rows/columns/cells (kept in ``text``; spans in memory only)
    hidden: HiddenText = field(default_factory=lambda: HiddenText(removed=False))


def _rgb(color) -> str | None:
    if color is None or getattr(color, "type", None) != "rgb":
        return None
    return normalize_rgb(color.rgb if isinstance(color.rgb, str) else None)


def _cell_hidden_kind(cell) -> str | None:
    font = cell.font
    if font is not None and font.sz is not None and float(font.sz) < TINY_FONT_PT:
        return "tiny_font"
    fill = cell.fill
    background = "FFFFFF"
    if fill is not None and fill.fill_type == "solid":
        background = _rgb(fill.fgColor)
        if background is None:
            return None                   # theme/indexed fill: not resolved
    if font is not None and invisible_on(_rgb(font.color), background):
        return "no_contrast"
    return None


def _hidden_in_sheet(ws, hidden: HiddenText) -> None:
    hidden_rows = {r for r, dim in ws.row_dimensions.items() if dim.hidden}
    hidden_cols: set[int] = set()
    for dim in ws.column_dimensions.values():
        if dim.hidden and dim.min and dim.max:
            hidden_cols.update(range(dim.min, dim.max + 1))
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is None or str(cell.value).strip() == "":
                continue
            value = str(cell.value)
            if cell.row in hidden_rows:
                hidden.add("hidden_row", value)
            elif cell.column in hidden_cols:
                hidden.add("hidden_column", value)
            else:
                kind = _cell_hidden_kind(cell)
                if kind:
                    hidden.add(kind, value)


class XlsxParser:
    """Parse XLSX bytes into a text representation and per-sheet rows."""

    def parse(self, data: bytes) -> XlsxParseResult:
        if not data:
            return XlsxParseResult()

        try:
            import openpyxl

            # Full (not read-only) mode: sheet state, row/column dimensions and cell styles
            # are only available there.
            wb = openpyxl.load_workbook(io.BytesIO(data), read_only=False, data_only=True)
            sheets: dict[str, list[list[str]]] = {}
            text_parts: list[str] = []
            hidden = HiddenText(removed=False)

            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                if not hasattr(ws, "iter_rows"):       # chartsheet: no cells
                    continue
                rows: list[list[str]] = []
                for row in ws.iter_rows(values_only=True):
                    str_row = [str(cell) if cell is not None else "" for cell in row]
                    rows.append(str_row)
                sheets[sheet_name] = rows
                text_parts.append(f"=== Sheet: {sheet_name} ===")
                for row in rows:
                    text_parts.append("\t".join(row))
                if ws.sheet_state in ("hidden", "veryHidden"):
                    hidden.add("hidden_sheet", "\n".join("\t".join(r) for r in rows) or sheet_name)
                else:
                    try:
                        _hidden_in_sheet(ws, hidden)
                    except Exception as exc:  # noqa: BLE001 - style read failure must not drop the data
                        logger.warning("xlsx_hidden_check_failed", error_type=type(exc).__name__)
                        hidden.counts["unchecked_sheet"] = hidden.counts.get("unchecked_sheet", 0) + 1

            wb.close()
            return XlsxParseResult(text="\n".join(text_parts), sheets=sheets, hidden=hidden)
        except Exception as exc:
            logger.warning("openpyxl parsing failed: %s", exc)
            return XlsxParseResult()
