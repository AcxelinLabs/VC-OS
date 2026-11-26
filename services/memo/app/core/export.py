"""Memo export as Markdown and PDF (specs F07-NR-07, F07-R-03; design D-2…D-4).

The export shows the memo exactly as stored: section text with its [n] citation markers and
[unsupported] labels, and per section the sources the memo has (no citation is added here). Every
export states the approval status and carries a confidentiality footer naming the workspace.

Text written by models or users is escaped: HTML in the Markdown file (a viewer cannot run markup),
ReportLab paragraph markup in the PDF. No model is called.
"""

from __future__ import annotations

import html
import io
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from shared.utils.logging import get_logger

logger = get_logger(__name__)

RETENTION_NOTE = "source deleted under the workspace's retention period"


@dataclass(frozen=True)
class ExportView:
    memo_id: str
    title: str
    tenant_id: str
    version: int
    status_line: str
    sections: dict
    recommendation: str | None = None
    composite_score: float | None = None
    review_required: bool = False
    guard_flags: list[str] = field(default_factory=list)
    exported_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


def _date(value: datetime | None) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if value else "unknown date"


def status_line(memo, version: int) -> str:
    """One sentence on where this version stands in the approval lifecycle."""
    if memo.approved_version == version and (memo.status == "approved" or version != memo.current_version):
        return f"Approved — version {version}, approved by user {memo.approved_by} on {_date(memo.approved_at)}."
    if version != memo.current_version:
        return f"Earlier version {version} — not approved."
    if memo.status == "pending_approval":
        return f"Pending approval — version {version}, submitted on {_date(memo.submitted_at)}. Not approved yet."
    return f"DRAFT — version {version}, not approved."


def footer_text(view: ExportView) -> str:
    return (f"Confidential — workspace {view.tenant_id}. Exported {_date(view.exported_at)} from VC-OS. "
            "Contains AI-generated analysis; check the approval status above.")


def _sections(view: ExportView):
    for name, section in (view.sections or {}).items():
        if not isinstance(section, dict):
            continue
        yield (name.replace("_", " ").title(), str(section.get("content") or ""),
               list(section.get("citations") or []), list(section.get("unsupported") or []))


def _source(c: dict) -> str:
    text = str(c.get("source_document") or "unknown source")
    if c.get("page_number") is not None:
        text += f", p. {c['page_number']}"
    claim = str(c.get("claim") or "")
    if claim:
        text += f' — for: "{claim}"'
    if c.get("source_deleted"):
        text += f" ({RETENTION_NOTE})"
    return text


# ---- Markdown --------------------------------------------------------------------------------

def _md(text: str) -> str:
    return html.escape(text, quote=False)


def render_markdown(view: ExportView) -> bytes:
    lines = [f"# {_md(view.title)}", "", f"**Status:** {_md(view.status_line)}", ""]
    facts = []
    if view.recommendation:
        facts.append(f"Recommendation: **{_md(view.recommendation)}**")
    if view.composite_score is not None:
        facts.append(f"Composite score: {view.composite_score:.1f}")
    if facts:
        lines += [" · ".join(facts), ""]
    if view.review_required:
        codes = ", ".join(_md(c) for c in view.guard_flags) or "no codes recorded"
        lines += [f"> **Needs human review:** the AI guardrails flagged this memo ({codes}).", ""]
    for heading, content, citations, unsupported in _sections(view):
        lines += [f"## {_md(heading)}", "", _md(content), ""]
        if unsupported:
            lines += [f"_{len(unsupported)} statement(s) in this section are not supported by the sources "
                      "and are marked [unsupported]._", ""]
        if citations:
            lines += ["**Sources**", ""]
            lines += [f"{i}. {_md(_source(c))}" for i, c in enumerate(citations, start=1)]
            lines.append("")
    lines += ["---", "", f"_{_md(footer_text(view))}_", ""]
    return "\n".join(lines).encode("utf-8")


# ---- PDF -------------------------------------------------------------------------------------

_FONT: tuple[str, str] | None = None


def _fonts() -> tuple[str, str]:
    """Register (regular, bold) TTF fonts once: DejaVu Sans in the image (wide Unicode coverage),
    else ReportLab's bundled Vera (Latin only), logged once (design D-3)."""
    global _FONT
    if _FONT:
        return _FONT
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    import reportlab

    dejavu = Path(os.getenv("MEMO_PDF_FONT_DIR", "/usr/share/fonts/truetype/dejavu"))
    if (dejavu / "DejaVuSans.ttf").is_file() and (dejavu / "DejaVuSans-Bold.ttf").is_file():
        regular, bold, family = dejavu / "DejaVuSans.ttf", dejavu / "DejaVuSans-Bold.ttf", "DejaVuSans"
    else:
        bundled = Path(reportlab.__file__).parent / "fonts"
        regular, bold, family = bundled / "Vera.ttf", bundled / "VeraBd.ttf", "Vera"
        logger.warning("memo_pdf_font_fallback", font=family, reason="dejavu_not_installed")
    pdfmetrics.registerFont(TTFont(f"{family}-Regular", str(regular)))
    pdfmetrics.registerFont(TTFont(f"{family}-Bold", str(bold)))
    _FONT = (f"{family}-Regular", f"{family}-Bold")
    return _FONT


def _para(text: str) -> str:
    return html.escape(text, quote=False).replace("\n", "<br/>")


def render_pdf(view: ExportView) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

    regular, bold = _fonts()
    body = ParagraphStyle("body", fontName=regular, fontSize=10, leading=14)
    small = ParagraphStyle("small", parent=body, fontSize=8.5, leading=11, textColor=colors.HexColor("#444444"))
    h1 = ParagraphStyle("h1", fontName=bold, fontSize=17, leading=21, spaceAfter=6)
    h2 = ParagraphStyle("h2", fontName=bold, fontSize=12.5, leading=16, spaceBefore=10, spaceAfter=4)
    label = ParagraphStyle("label", parent=small, fontName=bold)
    notice = ParagraphStyle("notice", parent=body, backColor=colors.HexColor("#FFF7E6"),
                            borderColor=colors.HexColor("#E0A800"), borderWidth=0.5, borderPadding=4)
    footer = footer_text(view)

    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFont(regular, 7.5)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(18 * mm, 10 * mm, footer[:160])
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    story = [Paragraph(_para(view.title), h1), Paragraph(f"<b>Status:</b> {_para(view.status_line)}", body)]
    facts = []
    if view.recommendation:
        facts.append(f"Recommendation: <b>{_para(view.recommendation)}</b>")
    if view.composite_score is not None:
        facts.append(f"Composite score: {view.composite_score:.1f}")
    if facts:
        story.append(Paragraph(" · ".join(facts), body))
    if view.review_required:
        codes = ", ".join(view.guard_flags) or "no codes recorded"
        story += [Spacer(1, 6), Paragraph(f"<b>Needs human review:</b> the AI guardrails flagged this memo "
                                          f"({_para(codes)}).", notice)]
    for heading, content, citations, unsupported in _sections(view):
        story += [Paragraph(_para(heading), h2), Paragraph(_para(content), body)]
        if unsupported:
            story.append(Paragraph(f"<i>{len(unsupported)} statement(s) in this section are not supported by "
                                   "the sources and are marked [unsupported].</i>", small))
        if citations:
            story += [Spacer(1, 4), Paragraph("Sources", label),
                      ListFlowable([ListItem(Paragraph(_para(_source(c)), small)) for c in citations],
                                   bulletType="1", bulletFontName=regular, bulletFontSize=8.5)]
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm,
                            bottomMargin=18 * mm, title=view.title[:200], author="VC-OS",
                            subject=f"Investment memo version {view.version}")
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return buf.getvalue()


class ExportFailed(Exception):
    """Rendering failed; the error type is logged, never the memo content."""


def render(view: ExportView, fmt: str) -> bytes:
    """Render ``md`` or ``pdf`` and count the outcome (F07-NR-12, alert VcosMemoExportFailing)."""
    from shared.observability.metrics import MEMO_EXPORTS_TOTAL

    try:
        body = render_markdown(view) if fmt == "md" else render_pdf(view)
    except Exception as exc:  # noqa: BLE001
        MEMO_EXPORTS_TOTAL.labels(format=fmt, outcome="error").inc()
        logger.error("memo_export_failed", memo_id=view.memo_id, format=fmt, error_type=type(exc).__name__)
        raise ExportFailed(type(exc).__name__) from None
    MEMO_EXPORTS_TOTAL.labels(format=fmt, outcome="ok").inc()
    return body


def filename(view: ExportView, ext: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in view.title)[:60].strip("-") or "memo"
    return f"{safe}-v{view.version}.{ext}"
