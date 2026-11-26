"""F27-T01/T02/T03: ingestion classifies with the shared vocabulary, records confidence,
and persists parser structure (slides with notes, sheets/CSV as tables)."""

import csv
import io
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.documents.types import CLASSIFIER_VERSION, DocType

from app.core.ingestion_service import IngestionService
from app.core.metadata_extractor import _EXTENSION_TO_TYPE, _TYPE_KEYWORDS, MetadataExtractor


# ----------------------------------------------------------------- vocabulary (T02)
def test_every_type_the_classifier_can_produce_is_a_shared_doc_type():
    produced = set(_EXTENSION_TO_TYPE.values()) | set(_TYPE_KEYWORDS)
    assert produced <= {t.value for t in DocType}


# ----------------------------------------------------------------- confidence (T01)
@pytest.mark.parametrize(
    "filename, text, expected_type, lo, hi",
    [
        ("model.xlsx", "", "financial_model", 0.9, 0.9),
        ("notes.pdf", "Our seed round and valuation and runway", "pitch_deck", 0.5, 0.85),
        ("notes.pdf", "nothing relevant", "document", 0.3, 0.3),
    ],
)
def test_classification_confidence(filename, text, expected_type, lo, hi):
    result = MetadataExtractor().extract(text=text, filename=filename)
    assert result.document_type == expected_type
    assert lo <= result.document_type_confidence <= hi


# ----------------------------------------------------------------- pipeline storage (T01/T03)
def _pptx_bytes() -> bytes:
    from pptx import Presentation

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Traction"
    slide.placeholders[1].text = "ARR grew 3x"
    slide.notes_slide.notes_text_frame.text = "Mention churn"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _xlsx_bytes() -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "P&L"
    ws.append(["Metric", "2025"])
    ws.append(["Revenue", "1200000"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _csv_bytes() -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerows([["Month", "MRR"], ["Jan", "100"], ["Feb", "120"]])
    return buf.getvalue().encode()


async def _ingest(filename: str, data: bytes):
    db = AsyncMock()

    def _add(obj):
        # A real flush assigns the primary key default; the mock must do the same,
        # because the Kafka event is built from doc.id.
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()

    db.add = MagicMock(side_effect=_add)
    s3 = MagicMock()
    s3.download_bytes.return_value = data
    dedup = MagicMock()
    dedup.check = AsyncMock(return_value=MagicMock(is_duplicate=False, content_hash="h" * 64))
    job = MagicMock()
    service = IngestionService(db=db, s3_client=s3, deduplicator=dedup)
    with patch("app.core.ingestion_service.kafka_producer"):
        await service.ingest(job=job, s3_key=f"tenants/t/raw/{uuid.uuid4()}/{filename}",
                             source_type="file_upload", source_ref="upload", tenant_id="tenant-a")
    added = [c.args[0] for c in db.add.call_args_list]
    return next(obj for obj in added if obj.__class__.__name__ == "RawDocument")


@pytest.mark.asyncio
async def test_pptx_persists_doc_type_and_slides_with_notes():
    doc = await _ingest("deck.pptx", _pptx_bytes())
    assert doc.doc_type == "pitch_deck"
    assert doc.doc_type_confidence == 0.9
    assert doc.classifier_version == CLASSIFIER_VERSION
    assert doc.sensitivity == "confidential"
    slide = doc.structure_json["slides"][0]
    assert slide["slide_number"] == 1 and slide["title"] == "Traction"
    assert "ARR grew 3x" in slide["text"] and slide["notes"] == "Mention churn"


@pytest.mark.asyncio
async def test_xlsx_persists_sheets_as_tables():
    doc = await _ingest("model.xlsx", _xlsx_bytes())
    assert doc.doc_type == "financial_model"
    assert doc.structure_json["table_sources"] == ["P&L"]
    assert doc.structure_json["tables"][0][0] == ["Metric", "2025"]


@pytest.mark.asyncio
async def test_csv_persists_one_table_with_header():
    doc = await _ingest("kpis.csv", _csv_bytes())
    assert doc.doc_type == "financial_model"
    table = doc.structure_json["tables"][0]
    assert table[0] == ["Month", "MRR"] and len(table) == 3
