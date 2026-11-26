"""DOCX parser using python-docx.

Hidden text (F02-T06 / NR-03): runs a reader cannot see are removed from the paragraph and
table text — the Word "hidden" property (``w:vanish``, direct or from the run/paragraph
style), fonts under 2 pt, and text whose colour has no contrast with its background (run
shading/highlight, paragraph shading, table-cell shading, document background, else white).
Theme and "auto" colours are not resolved and are treated as visible.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Any

from shared.utils.logging import get_logger

from app.core.parsers.hidden_text import TINY_FONT_PT, HiddenText, invisible_on, normalize_rgb

logger = get_logger(__name__)

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


@dataclass
class DocxParseResult:
    text: str = ""
    tables: list[list[list[str]]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    # F02-T06: text a reader cannot see (removed from ``text`` and ``tables``; spans in memory only)
    hidden: HiddenText = field(default_factory=HiddenText)


def _style_chain(style):
    while style is not None:
        yield style
        style = getattr(style, "base_style", None)


def _effective(run, paragraph, attr: str):
    """Direct run formatting, then the run's character style chain, then the paragraph style chain."""
    value = getattr(run.font, attr)
    if value is not None:
        return value
    for source in (getattr(run, "style", None), getattr(paragraph, "style", None)):
        for style in _style_chain(source):
            font = getattr(style, "font", None)
            if font is not None and getattr(font, attr) is not None:
                return getattr(font, attr)
    return None


def _effective_color(run, paragraph) -> str | None:
    from docx.enum.dml import MSO_COLOR_TYPE

    candidates = [run.font.color]
    for source in (getattr(run, "style", None), getattr(paragraph, "style", None)):
        candidates.extend(style.font.color for style in _style_chain(source) if getattr(style, "font", None))
    for color in candidates:
        if color is None or color.type is None:
            continue
        if color.type == MSO_COLOR_TYPE.RGB and color.rgb is not None:
            return str(color.rgb)
        return None          # theme / auto colour: not resolved → treated as visible
    return None


def _fill(element, path: str) -> str | None:
    """w:shd/@w:fill (or w:highlight/@w:val) under ``element``'s property child, normalised."""
    if element is None:
        return None
    node = element.find(path)
    if node is None:
        return None
    return normalize_rgb(node.get(f"{_W}fill") or node.get(f"{_W}val"))


class DocxParser:
    """Parse DOCX bytes into visible text, tables, and metadata."""

    def parse(self, data: bytes) -> DocxParseResult:
        if not data:
            return DocxParseResult()

        try:
            from docx import Document  # python-docx

            doc = Document(io.BytesIO(data))
            hidden = HiddenText()
            bg_node = doc.element.find(f"{_W}background")      # w:background/@w:color, else white page
            page_bg = (normalize_rgb(bg_node.get(f"{_W}color")) if bg_node is not None else None) or "FFFFFF"
            text = self._extract_text(doc, page_bg, hidden)
            tables = self._extract_tables(doc, page_bg, hidden)
            metadata = self._extract_metadata(doc)
            return DocxParseResult(text=text, tables=tables, metadata=metadata, hidden=hidden)
        except Exception as exc:
            logger.warning("python-docx parsing failed: %s", exc)
            return DocxParseResult()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _visible_paragraph_text(self, para: Any, background: str, hidden: HiddenText) -> str:
        """Paragraph text without hidden runs (para.text is used unchanged when nothing is hidden)."""
        from docx.text.hyperlink import Hyperlink

        para_bg = _fill(para._p.pPr, f"{_W}shd") or background
        pieces: list[tuple[str, str | None]] = []       # (text, hidden kind)
        for item in para.iter_inner_content():
            runs = item.runs if isinstance(item, Hyperlink) else [item]
            for run in runs:
                run_bg = (_fill(run._r.rPr, f"{_W}shd") or _fill(run._r.rPr, f"{_W}highlight") or para_bg)
                kind = None
                if _effective(run, para, "hidden"):
                    kind = "vanish"
                else:
                    size = _effective(run, para, "size")
                    if size is not None and size.pt < TINY_FONT_PT:
                        kind = "tiny_font"
                    elif invisible_on(normalize_rgb(_effective_color(run, para)), run_bg):
                        kind = "no_contrast"
                pieces.append((run.text, kind))
        if not any(kind for _, kind in pieces):
            return para.text
        for text, kind in pieces:
            if kind:
                hidden.add(kind, text)
        return "".join(text for text, kind in pieces if not kind)

    def _extract_text(self, doc: Any, background: str, hidden: HiddenText) -> str:
        paragraphs = [self._visible_paragraph_text(para, background, hidden) for para in doc.paragraphs]
        return "\n".join(p for p in paragraphs if p.strip())

    def _cell_text(self, cell: Any, background: str, hidden: HiddenText) -> str:
        cell_bg = _fill(cell._tc.tcPr, f"{_W}shd") or background
        return "\n".join(self._visible_paragraph_text(p, cell_bg, hidden) for p in cell.paragraphs).strip()

    def _extract_tables(self, doc: Any, background: str, hidden: HiddenText) -> list[list[list[str]]]:
        result: list[list[list[str]]] = []
        for table in doc.tables:
            rows: list[list[str]] = []
            for row in table.rows:
                cells = [self._cell_text(cell, background, hidden) for cell in row.cells]
                rows.append(cells)
            if rows:
                result.append(rows)
        return result

    def _extract_metadata(self, doc: Any) -> dict[str, Any]:
        meta: dict[str, Any] = {}
        try:
            core_props = doc.core_properties
            if core_props.author:
                meta["author"] = core_props.author
            if core_props.title:
                meta["title"] = core_props.title
            if core_props.subject:
                meta["subject"] = core_props.subject
            if core_props.created:
                meta["created"] = str(core_props.created)
            if core_props.modified:
                meta["modified"] = str(core_props.modified)
        except Exception as exc:
            logger.debug("Could not extract docx core properties: %s", exc)
        return meta
