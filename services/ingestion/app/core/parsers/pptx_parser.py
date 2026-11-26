"""PPTX parser using python-pptx.

Hidden text (F02-T06 / NR-03): text a viewer of the slide cannot see is removed from the slide
title/body text — runs under 2 pt, shapes placed entirely outside the slide, and runs whose
explicit colour has no contrast with the background behind them (the shape's solid fill, else
the slide → layout → master background; theme/scheme colours are resolved through the master's
colour map). Colours that cannot be resolved (gradients, pictures, colour modifiers, inherited
placeholder styles) are treated as visible. The deck is read without modification (XML is read
directly; python-pptx colour accessors would add elements).
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Any

from shared.utils.logging import get_logger

from app.core.parsers.hidden_text import TINY_FONT_PT, HiddenText, invisible_on, normalize_rgb

logger = get_logger(__name__)

_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
UNKNOWN = "unknown"          # a colour/fill that is specified but cannot be resolved
TRANSPARENT = "transparent"
_MODIFIERS = {"lumMod", "lumOff", "tint", "shade", "satMod", "alpha", "alphaMod", "hueMod", "satOff"}


@dataclass
class PptxSlide:
    slide_number: int
    title: str
    text: str
    notes: str


@dataclass
class PptxParseResult:
    slides: list[PptxSlide] = field(default_factory=list)
    text: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    # F02-T06: text a viewer cannot see (removed from slide text; spans in memory only)
    hidden: HiddenText = field(default_factory=HiddenText)


class _Theme:
    """Scheme colours of one slide master (theme clrScheme + the master's clrMap)."""

    def __init__(self, master: Any) -> None:
        self.clr_map: dict[str, str] = {}
        self.scheme: dict[str, str] = {}
        self.bg_style_is_placeholder_solid = False
        clr_map = master._element.find(f"{_P}clrMap")
        if clr_map is not None:
            self.clr_map = dict(clr_map.attrib)
        try:
            from lxml import etree
            from pptx.opc.constants import RELATIONSHIP_TYPE as RT

            root = etree.fromstring(master.part.part_related_by(RT.THEME).blob)
            scheme = root.find(f".//{_A}clrScheme")
            for child in (scheme if scheme is not None else []):
                name = etree.QName(child).localname
                value = child.find(f"{_A}srgbClr")
                sys_clr = child.find(f"{_A}sysClr")
                rgb = value.get("val") if value is not None else (sys_clr.get("lastClr") if sys_clr is not None else None)
                if rgb:
                    self.scheme[name] = rgb.upper()
            bg_styles = root.find(f".//{_A}bgFillStyleLst")
            if bg_styles is not None and len(bg_styles):
                first = bg_styles[0]
                ph = first.find(f"{_A}schemeClr")
                self.bg_style_is_placeholder_solid = (etree.QName(first).localname == "solidFill"
                                                      and ph is not None and ph.get("val") == "phClr"
                                                      and not len(ph))
        except Exception as exc:  # noqa: BLE001 - no theme → scheme colours stay unresolved
            logger.debug("pptx theme not readable: %s", type(exc).__name__)

    def colour(self, parent: Any) -> str | None:
        """Colour child of ``parent`` (a:solidFill, a:bgRef …) → 'RRGGBB' | UNKNOWN | None."""
        if parent is None:
            return None
        for child in parent:
            tag = child.tag.rsplit("}", 1)[-1]
            if tag not in ("srgbClr", "sysClr", "schemeClr", "prstClr", "scrgbClr", "hslClr"):
                continue
            if any(m.tag.rsplit("}", 1)[-1] in _MODIFIERS for m in child):
                return UNKNOWN
            if tag == "srgbClr":
                return normalize_rgb(child.get("val")) or UNKNOWN
            if tag == "sysClr":
                return normalize_rgb(child.get("lastClr")) or UNKNOWN
            if tag == "prstClr":
                return normalize_rgb(child.get("val")) or UNKNOWN
            if tag == "schemeClr":
                name = child.get("val", "")
                name = self.clr_map.get(name, name)
                return normalize_rgb(self.scheme.get(name)) or UNKNOWN
            return UNKNOWN
        return None

    def fill(self, props: Any) -> str | None:
        """Fill under spPr/bgPr → 'RRGGBB' | TRANSPARENT | UNKNOWN | None (not specified)."""
        if props is None:
            return None
        if props.find(f"{_A}noFill") is not None:
            return TRANSPARENT
        solid = props.find(f"{_A}solidFill")
        if solid is not None:
            return self.colour(solid) or UNKNOWN
        if any(props.find(f"{_A}{t}") is not None for t in ("gradFill", "blipFill", "pattFill", "grpFill")):
            return UNKNOWN
        return None

    def background(self, slide_like: Any) -> str | None:
        """p:cSld/p:bg of a slide, layout or master → 'RRGGBB' | UNKNOWN | None (not defined here)."""
        bg = slide_like._element.find(f"{_P}cSld/{_P}bg")
        if bg is None:
            return None
        bg_pr = bg.find(f"{_P}bgPr")
        if bg_pr is not None:
            value = self.fill(bg_pr)
            return UNKNOWN if value in (None, TRANSPARENT) else value
        bg_ref = bg.find(f"{_P}bgRef")
        if bg_ref is not None and bg_ref.get("idx") == "1001" and self.bg_style_is_placeholder_solid:
            return self.colour(bg_ref) or UNKNOWN
        return UNKNOWN


class PptxParser:
    """Parse PPTX bytes into per-slide visible text with metadata."""

    def parse(self, data: bytes) -> PptxParseResult:
        if not data:
            return PptxParseResult()

        try:
            from pptx import Presentation

            prs = Presentation(io.BytesIO(data))
            slides: list[PptxSlide] = []
            hidden = HiddenText()
            themes: dict[int, _Theme] = {}

            for idx, slide in enumerate(prs.slides, start=1):
                layout = slide.slide_layout
                master = layout.slide_master
                theme = themes.setdefault(id(master), _Theme(master))
                slide_bg = next((bg for bg in (theme.background(slide), theme.background(layout),
                                               theme.background(master)) if bg is not None), UNKNOWN)
                title, body_text = self._slide_text(slide, prs, theme, slide_bg, hidden)
                notes_text = self._get_slide_notes(slide)

                slides.append(
                    PptxSlide(
                        slide_number=idx,
                        title=title,
                        text=body_text,
                        notes=notes_text,
                    )
                )

            full_text = "\n\n".join(
                f"[Slide {s.slide_number}: {s.title}]\n{s.text}" for s in slides
            )

            meta: dict[str, Any] = {"slide_count": len(slides)}
            try:
                core = prs.core_properties
                if core.author:
                    meta["author"] = core.author
                if core.title:
                    meta["title"] = core.title
            except Exception:
                pass

            return PptxParseResult(slides=slides, text=full_text, metadata=meta, hidden=hidden)
        except Exception as exc:
            logger.warning("python-pptx parsing failed: %s", exc)
            return PptxParseResult()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _off_slide(shape: Any, prs: Any) -> bool:
        left, top, width, height = shape.left, shape.top, shape.width, shape.height
        if None in (left, top, width, height) or not prs.slide_width or not prs.slide_height:
            return False
        return (left + width <= 0 or top + height <= 0
                or left >= prs.slide_width or top >= prs.slide_height)

    def _visible_lines(self, shape: Any, prs: Any, theme: _Theme, slide_bg: str, hidden: HiddenText) -> list[str]:
        """Visible, non-empty paragraph lines of one text shape (hidden runs reported)."""
        off_slide = self._off_slide(shape, prs)
        shape_fill = theme.fill(shape._element.find(f"{_P}spPr"))
        if shape_fill is None and shape._element.find(f"{_P}style/{_A}fillRef") is not None \
                and shape._element.find(f"{_P}style/{_A}fillRef").get("idx") not in (None, "0"):
            shape_fill = UNKNOWN                     # filled by the shape style: not resolved
        background = slide_bg if shape_fill in (None, TRANSPARENT) else shape_fill
        lines: list[str] = []
        for para in shape.text_frame.paragraphs:
            pieces: list[tuple[str, str | None]] = []
            for run in para.runs:
                kind = "off_page" if off_slide else None
                r_pr = run._r.find(f"{_A}rPr")
                if kind is None and r_pr is not None:
                    size = r_pr.get("sz")
                    if size and size.isdigit() and int(size) / 100 < TINY_FONT_PT:
                        kind = "tiny_font"
                    else:
                        colour = theme.colour(r_pr.find(f"{_A}solidFill"))
                        if colour not in (None, UNKNOWN) and background not in (UNKNOWN, TRANSPARENT) \
                                and invisible_on(colour, background):
                            kind = "no_contrast"
                pieces.append((run.text, kind))
            if any(kind for _, kind in pieces):
                for text, kind in pieces:
                    if kind:
                        hidden.add(kind, text)
                line = "".join(text for text, kind in pieces if not kind).strip()
            else:
                line = para.text.strip()
            if line:
                lines.append(line)
        return lines

    def _slide_text(self, slide: Any, prs: Any, theme: _Theme, slide_bg: str, hidden: HiddenText) -> tuple[str, str]:
        """(visible title, visible body text) of one slide."""
        title_shape = None
        try:
            title_shape = slide.shapes.title
        except Exception:
            pass
        title = ""
        parts: list[str] = []
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            lines = self._visible_lines(shape, prs, theme, slide_bg, hidden)
            if title_shape is not None and shape.shape_id == title_shape.shape_id:
                title = "\n".join(lines).strip()
                continue
            parts.extend(lines)
        return title, "\n".join(parts)

    def _get_slide_notes(self, slide: Any) -> str:
        try:
            notes_slide = slide.notes_slide
            if notes_slide and notes_slide.notes_text_frame:
                return notes_slide.notes_text_frame.text.strip()
        except Exception:
            pass
        return ""
