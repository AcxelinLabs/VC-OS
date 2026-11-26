"""PDF parser using pdfminer.six for text and pdfplumber for tables.

Hidden text (F02-T06 / NR-03): every page is rendered (pdfium, through pdfplumber) and each
word's box is checked for visible contrast. A word whose box shows no contrast is not visible
to a reader — white or near-white text on white, text covered by a shape, invisible render
mode — and is removed. Words in fonts under 2 pt or entirely outside the page are removed too.
Rendering (not the text colour) is what decides, so white text on a dark band stays visible,
and the invisible OCR layer of a scanned page stays (the scan under it has contrast).
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Any

from shared.utils.logging import get_logger

from app.core.parsers.hidden_text import MIN_PIXEL_CONTRAST, TINY_FONT_PT, HiddenText

logger = get_logger(__name__)

RENDER_DPI = 100
MAX_CHECKED_PAGES = 300      # pages beyond this are reported as "unchecked_pages", not silently passed


@dataclass
class ParseResult:
    text: str = ""
    tables: list[list[list[str]]] = field(default_factory=list)
    page_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    # F02-T06: text a reader cannot see (removed from ``text`` and ``tables``; spans in memory only)
    hidden: HiddenText = field(default_factory=HiddenText)
    unchecked_pages: int = 0


def _char_key(ch: dict) -> tuple:
    return (round(ch["x0"], 2), round(ch["top"], 2), ch["text"])


def _hidden_words(page) -> tuple[HiddenText, set[tuple]]:
    """Hidden words on one pdfplumber page and the keys of their characters."""
    hidden = HiddenText()
    keys: set[tuple] = set()
    words = page.extract_words(extra_attrs=["size"], return_chars=True)
    if not words:
        return hidden, keys
    x0p, topp, x1p, bottomp = page.bbox
    image = None
    scale = RENDER_DPI / 72
    for word in words:
        kind = None
        if word["x1"] <= x0p or word["x0"] >= x1p or word["bottom"] <= topp or word["top"] >= bottomp:
            kind = "off_page"
        elif word["size"] < TINY_FONT_PT:
            kind = "tiny_font"
        else:
            if image is None:
                image = page.to_image(resolution=RENDER_DPI).original.convert("L")
            box = (max(0, int((word["x0"] - x0p) * scale)), max(0, int((word["top"] - topp) * scale)),
                   min(image.width, int((word["x1"] - x0p) * scale + 0.999)),
                   min(image.height, int((word["bottom"] - topp) * scale + 0.999)))
            if box[2] > box[0] and box[3] > box[1]:
                low, high = image.crop(box).getextrema()
                if high - low < MIN_PIXEL_CONTRAST:
                    kind = "no_contrast"
        if kind:
            hidden.add(kind, word["text"])
            keys.update(_char_key(ch) for ch in word["chars"])
    return hidden, keys


class PdfParser:
    """Parse PDF bytes into visible text, tables, and metadata."""

    def parse(self, data: bytes) -> ParseResult:
        if not data:
            return ParseResult()

        page_count, pdf_metadata = self._extract_metadata(data)
        hidden, tables, visible_text, unchecked = self._extract_visible(data)
        # Unchanged pdfminer text when nothing is hidden; otherwise the filtered page text.
        text = visible_text if hidden.spans else self._extract_text(data)
        if unchecked:            # reported (→ review), never silently passed
            hidden.counts["unchecked_pages"] = unchecked

        return ParseResult(
            text=text,
            tables=tables,
            page_count=page_count,
            metadata=pdf_metadata,
            hidden=hidden,
            unchecked_pages=unchecked,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _extract_text(self, data: bytes) -> str:
        try:
            from pdfminer.high_level import extract_text_to_fp
            from pdfminer.layout import LAParams

            output = io.StringIO()
            extract_text_to_fp(
                io.BytesIO(data),
                output,
                laparams=LAParams(),
                output_type="text",
                codec="utf-8",
            )
            return output.getvalue()
        except Exception as exc:
            logger.warning("pdfminer text extraction failed: %s", exc)
            return ""

    def _extract_visible(self, data: bytes) -> tuple[HiddenText, list[list[list[str]]], str, int]:
        """(hidden text, tables, visible page text, unchecked page count) in one pass."""
        hidden = HiddenText()
        tables: list[list[list[str]]] = []
        page_texts: list[str] = []
        unchecked = 0
        try:
            import pdfplumber

            with pdfplumber.open(io.BytesIO(data)) as pdf:
                for index, page in enumerate(pdf.pages):
                    view = page
                    if index < MAX_CHECKED_PAGES:
                        try:
                            page_hidden, keys = _hidden_words(page)
                        except Exception as exc:  # noqa: BLE001 - a render failure must not drop the page
                            logger.warning("pdf_hidden_text_check_failed", page=index + 1,
                                           error_type=type(exc).__name__)
                            page_hidden, keys = HiddenText(), set()
                            unchecked += 1
                        if keys:
                            hidden.merge(page_hidden)
                            view = page.filter(lambda obj, _k=keys: obj.get("object_type") != "char"
                                               or _char_key(obj) not in _k)
                    else:
                        unchecked += 1
                    page_texts.append(view.extract_text() or "")
                    for table in view.extract_tables():
                        if table:
                            # normalise None cells to empty string
                            tables.append([[cell if cell is not None else "" for cell in row] for row in table])
        except Exception as exc:
            logger.warning("pdfplumber extraction failed: %s", exc)
        return hidden, tables, "\n\n".join(page_texts), unchecked

    def _extract_metadata(self, data: bytes) -> tuple[int, dict[str, Any]]:
        try:
            import pdfplumber

            with pdfplumber.open(io.BytesIO(data)) as pdf:
                page_count = len(pdf.pages)
                meta: dict[str, Any] = {}
                if pdf.metadata:
                    for key, val in pdf.metadata.items():
                        if isinstance(val, (str, int, float, bool)):
                            meta[key] = val
                return page_count, meta
        except Exception as exc:
            logger.warning("pdfplumber metadata extraction failed: %s", exc)
            return 0, {}
