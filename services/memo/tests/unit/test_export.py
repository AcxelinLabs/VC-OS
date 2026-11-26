"""F07-NR-07, F07-R-03, design D-2…D-4: Markdown and PDF exports (real ReportLab, parsed with pypdf)."""

import io
from datetime import datetime, timezone
from types import SimpleNamespace

from pypdf import PdfReader

from app.core import export as ex

SECTIONS = {
    "executive_summary": {
        "content": "Helios Grid has $1M ARR [1]. <script>alert(1)</script> It will dominate [unsupported].",
        "citations": [
            {"claim": "Helios Grid has $1M ARR", "source_document": "deck.pdf", "source_chunk_id": "c1",
             "page_number": 3, "confidence": 0.9, "source_document_id": "d1", "source_deleted": False},
            {"claim": "Team of 12", "source_document": "memo-notes.pdf", "source_chunk_id": "c2",
             "page_number": None, "confidence": 0.8, "source_document_id": "d2", "source_deleted": True},
        ],
        "unsupported": ["It will dominate."],
    },
    "team": {"content": "Gründerin Zoë Ångström leads the team.", "citations": [], "unsupported": []},
}


def _view(**over):
    base = dict(memo_id="m1", title="Investment memo: Helios Grid", tenant_id="vc-fund-a", version=3,
                status_line="Approved — version 3, approved by user p-1 on 2026-11-22 10:00 UTC.",
                sections=SECTIONS, recommendation="watch", composite_score=72.5, review_required=True,
                guard_flags=["grounding:unsupported_claims"],
                exported_at=datetime(2026, 11, 22, 11, 0, tzinfo=timezone.utc))
    return ex.ExportView(**{**base, **over})


def test_markdown_has_status_sections_every_stored_citation_and_the_footer():
    md = ex.render_markdown(_view()).decode("utf-8")
    assert md.startswith("# Investment memo: Helios Grid")
    assert "**Status:** Approved — version 3" in md
    assert "## Executive Summary" in md and "## Team" in md
    assert '1. deck.pdf, p. 3 — for: "Helios Grid has $1M ARR"' in md
    assert f'2. memo-notes.pdf — for: "Team of 12" ({ex.RETENTION_NOTE})' in md
    assert md.count("for: ") == 2                                  # no citation added at export (F07-R-03)
    assert "1 statement(s) in this section are not supported" in md and "[unsupported]" in md
    assert "Needs human review" in md and "grounding:unsupported_claims" in md
    assert "Confidential — workspace vc-fund-a." in md
    assert "Gründerin Zoë Ångström" in md


def test_markdown_escapes_html_from_model_or_user_text():
    md = ex.render_markdown(_view(title="<img src=x onerror=alert(1)>")).decode("utf-8")
    assert "<script>" not in md and "&lt;script&gt;" in md
    assert "<img" not in md and "&lt;img" in md


def test_pdf_is_a_real_pdf_with_status_citations_and_a_footer_on_every_page():
    long = {f"section_{i}": {"content": "Revenue grew 40 percent year over year. " * 60, "citations": [],
                             "unsupported": []} for i in range(4)}
    data = ex.render_pdf(_view(sections={**SECTIONS, **long}))
    assert data.startswith(b"%PDF-")
    reader = PdfReader(io.BytesIO(data))
    assert len(reader.pages) >= 2
    pages = [p.extract_text() for p in reader.pages]
    text = "\n".join(pages)
    assert "Approved — version 3" in text
    assert "deck.pdf, p. 3" in text and "retention period" in text
    assert "<script>alert(1)</script>" in text                    # shown as text, not interpreted as markup
    for page in pages:
        assert "Confidential — workspace vc-fund-a." in page
    assert reader.metadata.title == "Investment memo: Helios Grid"


def _memo(**over):
    base = dict(status="draft", current_version=2, approved_version=None, approved_by=None, approved_at=None,
                submitted_at=None)
    return SimpleNamespace(**{**base, **over})


def test_status_line_for_each_lifecycle_state():
    when = datetime(2026, 11, 22, 10, 0, tzinfo=timezone.utc)
    assert ex.status_line(_memo(), 2) == "DRAFT — version 2, not approved."
    assert ex.status_line(_memo(status="pending_approval", submitted_at=when), 2).startswith("Pending approval")
    approved = _memo(status="approved", approved_version=2, approved_by="p-1", approved_at=when)
    assert ex.status_line(approved, 2) == "Approved — version 2, approved by user p-1 on 2026-11-22 10:00 UTC."
    redraft = _memo(status="draft", current_version=3, approved_version=2, approved_by="p-1", approved_at=when)
    assert ex.status_line(redraft, 2).startswith("Approved — version 2")      # the approved snapshot
    assert ex.status_line(redraft, 3) == "DRAFT — version 3, not approved."
    assert ex.status_line(redraft, 1) == "Earlier version 1 — not approved."


def test_filename_is_safe():
    assert ex.filename(_view(title='Memo: "A/B" <x>'), "pdf") == "Memo---A-B---x-v3.pdf"


def test_a_broken_pdf_font_fails_the_export_and_is_counted(tmp_path, monkeypatch):
    from shared.observability.metrics import MEMO_EXPORTS_TOTAL

    (tmp_path / "DejaVuSans.ttf").write_bytes(b"not a font")
    (tmp_path / "DejaVuSans-Bold.ttf").write_bytes(b"not a font")
    monkeypatch.setenv("MEMO_PDF_FONT_DIR", str(tmp_path))
    monkeypatch.setattr(ex, "_FONT", None)
    errors = MEMO_EXPORTS_TOTAL.labels(format="pdf", outcome="error")
    before = errors._value.get()
    try:
        ex.render(_view(), "pdf")
        raise AssertionError("expected ExportFailed")
    except ex.ExportFailed:
        pass
    assert errors._value.get() == before + 1
    ok = MEMO_EXPORTS_TOTAL.labels(format="md", outcome="ok")
    n = ok._value.get()
    assert ex.render(_view(), "md").startswith(b"# Investment memo")
    assert ok._value.get() == n + 1
