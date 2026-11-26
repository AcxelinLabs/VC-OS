"""Hidden-text detection for the document parsers (specs F02-NR-03, F02-T06).

Text a human reader cannot see — white-on-white or covered text, sub-2pt fonts, text placed
outside the page, Word "hidden" runs, CSS ``display:none`` — is a known way to slip
instructions to an AI model. Each parser reports such text in a :class:`HiddenText`:

- ``counts``: kind → number of hidden spans (content-free; stored and used as reason codes);
- ``spans``: the hidden strings, kept IN MEMORY ONLY for the C4 check and the injection scan
  at ingestion — never stored, indexed, logged or sent to a model;
- ``removed``: whether the parser excluded the spans from the text it returns. PDF, DOCX,
  PPTX and HTML/email remove them (invisible text has no reading value). Spreadsheets keep
  them (``removed=False``): hidden sheets, rows, columns and helper cells routinely hold real
  calculation data, so they are flagged for review but not dropped.

Kinds: ``no_contrast`` (text colour equals its background, or the rendered word has no
visible contrast), ``tiny_font`` (< 2 pt), ``off_page``, ``vanish`` (DOCX hidden property),
``css_hidden`` (display:none, visibility:hidden, opacity:0, ``hidden`` attribute),
``hidden_sheet``, ``hidden_row``, ``hidden_column``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

TINY_FONT_PT = 2.0           # no legitimate reading text is set below 2 pt
MIN_CONTRAST_RATIO = 1.3     # WCAG contrast ratio; white vs #F8F8F8 ≈ 1.06, light grey #999 ≈ 2.8
MIN_PIXEL_CONTRAST = 24      # PDF render check: max-min luminance (0-255) inside a word's box


@dataclass
class HiddenText:
    counts: dict[str, int] = field(default_factory=dict)
    spans: list[str] = field(default_factory=list)
    removed: bool = True

    def add(self, kind: str, text: str) -> None:
        if not text or not text.strip():
            return
        self.counts[kind] = self.counts.get(kind, 0) + 1
        self.spans.append(text)

    def merge(self, other: "HiddenText") -> None:
        for kind, n in other.counts.items():
            self.counts[kind] = self.counts.get(kind, 0) + n
        self.spans.extend(other.spans)

    def __bool__(self) -> bool:
        return bool(self.counts)


# ------------------------------------------------------------------ colour helpers
_NAMED = {
    "white": "FFFFFF", "black": "000000", "red": "FF0000", "green": "008000", "blue": "0000FF",
    "yellow": "FFFF00", "gray": "808080", "grey": "808080", "silver": "C0C0C0", "navy": "000080",
    "cyan": "00FFFF", "magenta": "FF00FF", "lightgray": "D3D3D3", "lightgrey": "D3D3D3",
    "darkgray": "A9A9A9", "darkgrey": "A9A9A9", "darkblue": "00008B", "darkred": "8B0000",
    "darkgreen": "006400", "lightgreen": "90EE90", "darkyellow": "808000", "darkcyan": "008B8B",
    "darkmagenta": "8B008B", "whitesmoke": "F5F5F5", "snow": "FFFAFA", "ivory": "FFFFF0",
}


def normalize_rgb(value: object) -> str | None:
    """'#fff', 'FFFFFF', 'FFFFFFFF' (ARGB), 'rgb(255,255,255)', 'white' → 'FFFFFF'; else None."""
    if value is None:
        return None
    s = str(value).strip().lower()
    if not s or s in ("auto", "none", "transparent", "inherit", "initial", "currentcolor"):
        return None
    if s in _NAMED:
        return _NAMED[s]
    m = re.fullmatch(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*(?:,\s*([\d.]+)\s*)?\)", s)
    if m:
        if m.group(4) is not None and float(m.group(4)) == 0:
            return None                      # fully transparent: not a colour
        return "".join(f"{min(int(g), 255):02X}" for g in m.groups()[:3])
    s = s.lstrip("#")
    if re.fullmatch(r"[0-9a-f]{3}", s):
        return "".join(ch * 2 for ch in s).upper()
    if re.fullmatch(r"[0-9a-f]{6}", s):
        return s.upper()
    if re.fullmatch(r"[0-9a-f]{8}", s):        # ARGB (spreadsheets)
        return s[2:].upper()
    return None


def _channel(c: int) -> float:
    v = c / 255
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4


def luminance(rgb: str) -> float:
    r, g, b = (int(rgb[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast_ratio(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def invisible_on(text_rgb: str | None, background_rgb: str | None) -> bool:
    """True when both colours are known and the text cannot be distinguished from its background."""
    if not text_rgb or not background_rgb:
        return False
    return contrast_ratio(text_rgb, background_rgb) < MIN_CONTRAST_RATIO


# ------------------------------------------------------------------ HTML / CSS
_DISPLAY_NONE = re.compile(r"(?:^|;)\s*display\s*:\s*none\b", re.I)
_VISIBILITY_HIDDEN = re.compile(r"(?:^|;)\s*visibility\s*:\s*(?:hidden|collapse)\b", re.I)
_OPACITY_ZERO = re.compile(r"(?:^|;)\s*opacity\s*:\s*0*(?:\.0+)?\s*(?:;|$)", re.I)
_FONT_SIZE = re.compile(r"(?:^|;)\s*font-size\s*:\s*([\d.]+)\s*(px|pt|em|rem|%)?", re.I)
_OFFSCREEN = re.compile(r"(?:^|;)\s*(?:left|top|text-indent|margin-left)\s*:\s*-\s*\d{3,}(?:\.\d+)?\s*(?:px|pt|em|rem)?", re.I)
_CLIP_ZERO = re.compile(r"(?:^|;)\s*(?:max-height|height|width|max-width)\s*:\s*0(?:px)?\s*(?:;|$)", re.I)
_OVERFLOW_HIDDEN = re.compile(r"overflow\s*:\s*hidden", re.I)
_COLOR = re.compile(r"(?:^|;)\s*color\s*:\s*([^;]+)", re.I)
_BACKGROUND = re.compile(r"(?:^|;)\s*background(?:-color)?\s*:\s*([^;]+)", re.I)
_TINY_PX = 2.7               # 2 pt ≈ 2.7 px


def css_hidden_kind(style: str) -> str | None:
    """Kind of hiding expressed by one CSS declaration block, or None if the text is visible."""
    if not style:
        return None
    if _DISPLAY_NONE.search(style) or _VISIBILITY_HIDDEN.search(style) or _OPACITY_ZERO.search(style):
        return "css_hidden"
    if _CLIP_ZERO.search(style) and _OVERFLOW_HIDDEN.search(style):
        return "css_hidden"
    m = _FONT_SIZE.search(style)
    if m:
        size, unit = float(m.group(1)), (m.group(2) or "px").lower()
        px = size * {"px": 1.0, "pt": 1.333, "em": 16.0, "rem": 16.0, "%": 0.16}[unit]
        if px < _TINY_PX:
            return "tiny_font"
    if _OFFSCREEN.search(style):
        return "off_page"
    colour, background = _COLOR.search(style), _BACKGROUND.search(style)
    if colour and background:
        bg_value = background.group(1).strip().split()[0] if background.group(1).strip() else ""
        if invisible_on(normalize_rgb(colour.group(1).strip()), normalize_rgb(bg_value)):
            return "no_contrast"
    return None


def _strip_media_blocks(css: str) -> str:
    """Drop @media/@supports blocks (conditional rules, e.g. mobile-only hiding)."""
    out, i = [], 0
    while i < len(css):
        at = css.find("@", i)
        if at < 0:
            out.append(css[i:])
            break
        out.append(css[i:at])
        brace = css.find("{", at)
        if brace < 0:
            break
        depth, j = 1, brace + 1
        while j < len(css) and depth:
            depth += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
        i = j
    return "".join(out)


_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")


def remove_hidden_html(soup) -> HiddenText:
    """Remove hidden elements from a BeautifulSoup tree IN PLACE and report them.

    Covers the ``hidden`` attribute, ``<template>``, inline ``style`` and unconditional rules in
    ``<style>`` blocks (selectors resolved with soupsieve; @media rules are ignored because
    they hide content only on some screens). External stylesheets are not fetched.
    """
    hidden = HiddenText()
    flagged: list[tuple[object, str]] = []
    for style_tag in soup.find_all("style"):
        css = _strip_media_blocks(re.sub(r"/\*.*?\*/", "", style_tag.get_text() or "", flags=re.S))
        for selectors, declarations in _RULE.findall(css):
            kind = css_hidden_kind(declarations)
            if not kind:
                continue
            for selector in selectors.split(","):
                selector = selector.strip()
                if not selector or ":" in selector:          # pseudo-classes (:hover …) are state-dependent
                    continue
                try:
                    flagged.extend((el, kind) for el in soup.select(selector))
                except Exception:  # noqa: BLE001 - unsupported selector syntax: skip that selector
                    continue
    for el in soup.find_all(True):
        if el.name == "template":
            flagged.append((el, "css_hidden"))
        elif el.has_attr("hidden"):
            flagged.append((el, "css_hidden"))
        else:
            kind = css_hidden_kind(el.get("style", ""))
            if kind:
                flagged.append((el, kind))
    for el, kind in flagged:
        if getattr(el, "decomposed", False) or el.parent is None:
            continue                                 # already removed with an ancestor
        if el.name in ("style", "script", "head", "title", "meta", "link"):
            continue
        hidden.add(kind, el.get_text(" ", strip=True))
        el.decompose()
    return hidden
