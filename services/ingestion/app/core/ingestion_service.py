"""Orchestration: parse → metadata → dedup → DB → Kafka."""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from shared.documents.types import CLASSIFIER_VERSION, DEFAULT_SENSITIVITY, assignable_doc_type
from shared.events.producer import kafka_producer
from shared.events.schemas import (
    DeadLetterEvent,
    DocumentQuarantinedEvent,
    GuardReviewRequestedEvent,
    IngestionRawEvent,
)
from shared.events.topics import KafkaTopic
from shared.llm.guard.detectors import detect_c4, detect_injection, mask_c4
from shared.observability.metrics import (
    DOCUMENTS_QUARANTINED_TOTAL,
    GUARD_FINDINGS_TOTAL,
    QUARANTINE_DECISIONS_TOTAL,
)
from shared.utils.logging import get_logger

from app.core.antivirus import ClamAV, MalwareFound, ScanUnavailable
from app.core.deduplicator import Deduplicator
from app.core.metadata_extractor import MetadataExtractor
from app.core.parsers.hidden_text import HiddenText
from app.core.s3_client import S3Client, document_key, is_upload_key
from app.models.ingestion_job import IngestionJob
from app.models.raw_document import RawDocument

logger = get_logger(__name__)

HIDDEN_TEXT_PURPOSE = "ingestion.hidden_text"   # metric/review purpose label (F02-T06)

# Map file extensions to parser classes (lazy import to avoid heavy deps at startup)
_EXT_TO_PARSER: dict[str, str] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".doc": "docx",
    ".xlsx": "xlsx",
    ".xls": "xlsx",
    ".pptx": "pptx",
    ".ppt": "pptx",
    ".html": "html",
    ".htm": "html",
    ".eml": "email",
    ".msg": "email",
    ".csv": "csv",
    ".txt": "html",  # treat plain text like html (no tags to strip, will just pass through)
}


def _get_parser(file_type: str):
    """Return a parser instance for the given file extension."""
    from app.core.parsers.pdf_parser import PdfParser
    from app.core.parsers.docx_parser import DocxParser
    from app.core.parsers.xlsx_parser import XlsxParser
    from app.core.parsers.pptx_parser import PptxParser
    from app.core.parsers.html_parser import HtmlParser
    from app.core.parsers.email_parser import EmailParser
    from app.core.parsers.csv_parser import CsvParser

    parsers = {
        "pdf": PdfParser,
        "docx": DocxParser,
        "xlsx": XlsxParser,
        "pptx": PptxParser,
        "html": HtmlParser,
        "email": EmailParser,
        "csv": CsvParser,
    }
    cls = parsers.get(file_type)
    if cls is None:
        return None
    return cls()


class IngestionService:
    """
    Orchestrates the full ingestion pipeline for a single document:
    1. Download bytes from S3
    2. Deduplicate by SHA-256 hash
    3. Parse content (text + tables + metadata)
    4. Extract heuristic metadata
    5. Persist RawDocument to DB
    6. Update IngestionJob status and COMMIT
    7. Publish IngestionRawEvent to Kafka (after the commit; failure → job "publish_failed")
    """

    def __init__(
        self,
        db: AsyncSession,
        s3_client: Optional[S3Client] = None,
        deduplicator: Optional[Deduplicator] = None,
        metadata_extractor: Optional[MetadataExtractor] = None,
        scanner: Optional[ClamAV] = None,
    ) -> None:
        self.db = db
        self.s3 = s3_client or S3Client()
        self.dedup = deduplicator or Deduplicator()
        self.meta_extractor = metadata_extractor or MetadataExtractor()
        self.scanner = scanner or ClamAV()

    def _discard(self, s3_key: str, tenant_id) -> None:
        """Best-effort removal of an object no document row refers to (never raises)."""
        try:
            self.s3.delete_object(s3_key, str(tenant_id))
        except Exception as exc:  # noqa: BLE001 — an orphan object is harmless; ingestion must not fail
            logger.warning("ingestion_object_cleanup_failed", error_type=type(exc).__name__)

    async def ingest(
        self,
        job: IngestionJob,
        s3_key: str,
        source_type: str,
        source_ref: str,
        tenant_id: uuid.UUID,
        replaces: Optional[RawDocument] = None,
    ) -> RawDocument:
        """Run the full pipeline. Updates job in-place. Returns the RawDocument.

        ``replaces`` (F30-T14): the caller's latest version of the document this upload replaces.
        The new row is version n + 1 of the same family; the replaced row is never changed.
        """
        await self._set_job_status(job, "running")

        filename = PurePosixPath(s3_key).name
        ext = PurePosixPath(filename).suffix.lower()
        file_type = _EXT_TO_PARSER.get(ext, "html")
        upload_key, stored_key = s3_key, None

        try:
            # 1. Download
            data = self.s3.download_bytes(s3_key)

            # 1b. Virus scan BEFORE anything is stored, parsed or analysed (owner decision 2026-11-23,
            # all uploads). Fail closed: no verdict → refused. Raises MalwareFound / ScanUnavailable.
            verdict = await self.scanner.scan(data)
            if not verdict.clean:
                raise MalwareFound(verdict.signature or "unknown")

            # 2. Deduplication
            dedup_result = await self.dedup.check(self.db, data, tenant_id)
            if dedup_result.is_duplicate:
                logger.info(
                    "Skipping duplicate document: existing_id=%s", dedup_result.existing_id
                )
                await self._set_job_status(job, "skipped_duplicate", document_id=dedup_result.existing_id)
                from app.models.raw_document import RawDocument as _RD
                from sqlalchemy import select
                stmt = select(_RD).where(_RD.id == dedup_result.existing_id)
                result = await self.db.execute(stmt)
                return result.scalar_one()

            # 2b. F30-T14: keep the original under a key no upload URL points to, written from the
            # SAME bytes that are parsed, so the stored file can never differ from what was analysed.
            if is_upload_key(upload_key, tenant_id):
                stored_key = document_key(tenant_id, filename)
                await asyncio.to_thread(self.s3.upload_bytes, data, stored_key)
                s3_key = stored_key

            # 3. Parse
            parsed_text, raw_metadata, tables, structure, hidden = self._parse(data, file_type, s3_key)

            # 3b. C4 check BEFORE anything is stored, indexed or sent to a model (F02-NR-07).
            # Hidden text is checked too: it is not stored, but C4 data in it is still C4.
            c4 = detect_c4(_classification_text(parsed_text, structure, raw_metadata, hidden))
            # 3c. Hidden text (F02-T06 / NR-03): counts + injection codes only, never the text
            flags = content_flags(hidden)

            # 4. Extract heuristic metadata
            extracted = self.meta_extractor.extract(
                text=parsed_text,
                filename=filename,
                raw_metadata=raw_metadata,
            )
            metadata_json: dict = {
                "company_name": extracted.company_name,
                "document_date": extracted.document_date,
                "document_type": extracted.document_type,
                "author": extracted.author,
                "tables_count": len(tables),
                **raw_metadata,
            }

            # 5. Persist RawDocument (a C4 document keeps NO text or structure)
            quarantined = bool(c4)
            if quarantined:
                metadata_json = {"tables_count": len(tables), "file_name": filename}
            doc = RawDocument(
                tenant_id=tenant_id,
                source_type=source_type,
                source_ref=source_ref,
                s3_key=s3_key,
                file_type=ext.lstrip(".") or "unknown",
                parsed_text=None if quarantined else parsed_text,
                metadata_json=metadata_json,
                content_hash=dedup_result.content_hash,
                status="quarantined" if quarantined else "parsed",
                # F27-T01: persisted classification read by the RAG consumer.
                doc_type=str(assignable_doc_type(extracted.document_type)),   # never a reserved type (F30-NR-06)
                doc_type_confidence=extracted.document_type_confidence,
                classifier_version=CLASSIFIER_VERSION,
                sensitivity=DEFAULT_SENSITIVITY,
                structure_json=None if quarantined else (structure or None),
                quarantine_reasons_json=dict(c4.counts) if quarantined else None,
                quarantined_at=datetime.now(tz=timezone.utc) if quarantined else None,
                content_flags_json=flags,
                # F30-T14: a replacement is the next version of the same family
                version_number=(replaces.version_number + 1) if replaces else 1,
                version_root_id=(replaces.version_root_id or replaces.id) if replaces else None,
                previous_version_id=replaces.id if replaces else None,
            )
            self.db.add(doc)
            await self.db.flush()  # get doc.id before commit (unique successor index: a race → IntegrityError)

            # 6. Commit the document and job BEFORE publishing (SYS-T14): consumers load
            # the row by id, so an event published before the commit could be consumed
            # while the row is still invisible ("not found" → offset committed → never indexed).
            await self._set_job_status(job, "quarantined" if quarantined else "completed", document_id=doc.id)
            await self.db.commit()
            if stored_key:   # the upload object is no longer needed; the stored original is the record
                await asyncio.to_thread(self._discard, upload_key, tenant_id)
        except (MalwareFound, ScanUnavailable) as exc:
            # Nothing was stored or parsed yet: delete the uploaded object, record the outcome on the
            # job (a code, no content), no dead letter (re-processing the same bytes cannot help).
            from shared.observability.metrics import UPLOADS_REFUSED_TOTAL

            malware = isinstance(exc, MalwareFound)
            await asyncio.to_thread(self._discard, upload_key, tenant_id)
            UPLOADS_REFUSED_TOTAL.labels(reason="malware" if malware else "scan_unavailable").inc()
            await self._set_job_status(job, "rejected_malware" if malware else "scan_unavailable",
                                       error=("malware:" + exc.signature) if malware else ("scan:" + exc.reason))
            await self.db.commit()
            raise
        except Exception as exc:
            logger.exception("Ingestion failed for s3_key=%s: %s", s3_key, exc)
            if stored_key:                                   # no row refers to the stored copy
                await asyncio.to_thread(self._discard, stored_key, tenant_id)
            await self._set_job_status(job, "failed", error=str(exc))
            await self.db.commit()
            await self._publish_dead_letter(job, tenant_id, source_type, source_ref, s3_key, exc)
            raise

        if flags:
            record_hidden_text_metrics(flags)
        if quarantined:
            # Not indexed, no entity extraction: only the admin is told (approval review item).
            # The hidden-text review is requested if/when a masked copy is released.
            DOCUMENTS_QUARANTINED_TOTAL.labels(source_type=source_type, file_type=file_type).inc()
            logger.warning("document_quarantined", document_id=str(doc.id), codes=",".join(sorted(c4.counts)))
            await self._publish_quarantine(doc, file_type, source_type, job)
            return doc

        # 7. Publish the event. The tenant comes from the caller's verified context
        # (F01-NR-08: producers never take it from content). publish() is synchronous
        # (kafka-python flushes), so it runs in a worker thread instead of blocking the
        # event loop; it was previously awaited directly, which raised TypeError after
        # every successful send and logged a false "publish failed".
        event = IngestionRawEvent(
            document_id=doc.id,
            tenant_id=str(tenant_id),
            source_type=source_type,
            source_ref=source_ref,
            s3_key=s3_key,
            file_type=file_type,
        )
        try:
            await asyncio.to_thread(kafka_producer.publish, KafkaTopic.INGESTION_RAW, event, str(doc.id))
        except Exception as kafka_exc:  # noqa: BLE001
            # The document is stored but will not be indexed until the event is re-sent;
            # make that visible on the job instead of hiding it.
            logger.error("ingestion_event_publish_failed", document_id=str(doc.id),
                         error_type=type(kafka_exc).__name__)
            await self._set_job_status(job, "publish_failed", document_id=doc.id,
                                       error=f"event_publish_failed: {type(kafka_exc).__name__}")
            await self.db.commit()

        if flags:
            await self._request_hidden_text_review(doc, flags, job)
        logger.info("Ingestion complete: document_id=%s s3_key=%s", doc.id, s3_key)
        return doc

    # ------------------------------------------------------------------ parsing
    @staticmethod
    def _parse(data: bytes, file_type: str, s3_key: str) -> tuple[str, dict, list, dict, HiddenText]:
        """Parse bytes -> (visible text, raw_metadata, tables, structure, hidden text). A parser
        error yields empty text (logged without content), as before. Hidden-text spans are for
        the C4 check and the injection scan only; they are never stored."""
        parser = _get_parser(file_type)
        parsed_text = ""
        raw_metadata: dict = {}
        tables: list = []
        # F27-T03: parser structure kept for structure-aware RAG chunkers.
        structure: dict = {}
        hidden = HiddenText()
        if parser is not None:
            try:
                pr = parser.parse(data)
                hidden = getattr(pr, "hidden", None) or hidden
                if file_type == "pdf":
                    parsed_text, tables, raw_metadata = pr.text, pr.tables, pr.metadata
                    structure["page_count"] = pr.page_count
                elif file_type == "docx":
                    parsed_text, tables, raw_metadata = pr.text, pr.tables, pr.metadata
                elif file_type == "xlsx":
                    parsed_text = pr.text
                    raw_metadata = {"sheets": list(pr.sheets.keys())}
                    tables = [rows for rows in pr.sheets.values() if rows]
                    structure["table_sources"] = [name for name, rows in pr.sheets.items() if rows]
                elif file_type == "pptx":
                    parsed_text, raw_metadata = pr.text, pr.metadata
                    structure["slides"] = [
                        {"slide_number": sl.slide_number, "title": sl.title, "text": sl.text, "notes": sl.notes}
                        for sl in pr.slides
                    ]
                elif file_type == "html":
                    parsed_text = pr.text
                    raw_metadata = {"title": pr.title}
                elif file_type == "email":
                    parsed_text = pr.body
                    raw_metadata = {"subject": pr.subject, "from": pr.sender, "to": pr.recipients, "date": pr.date}
                elif file_type == "csv":
                    parsed_text = pr.text
                    raw_metadata = {"headers": pr.headers}
                    if pr.headers or pr.rows:
                        tables = [[list(pr.headers), *[list(r) for r in pr.rows]]]
            except Exception as parse_exc:  # noqa: BLE001
                logger.warning("parser_error", file_type=file_type, error_type=type(parse_exc).__name__)
        if tables:
            structure["tables"] = tables
        return parsed_text, raw_metadata, tables, structure, hidden

    # ------------------------------------------------------------------ quarantine (F02-T05)
    async def _publish_quarantine(self, doc: RawDocument, file_type: str, source_type: str, job) -> None:
        event = DocumentQuarantinedEvent(tenant_id=str(doc.tenant_id), document_id=doc.id,
                                         codes=dict(doc.quarantine_reasons_json or {}), file_type=file_type,
                                         source_type=source_type)
        try:
            await asyncio.to_thread(kafka_producer.publish, KafkaTopic.INGESTION_QUARANTINED, event, str(doc.id))
        except Exception as exc:  # noqa: BLE001 - the document stays quarantined; make the failure visible
            logger.error("quarantine_event_publish_failed", document_id=str(doc.id), error_type=type(exc).__name__)
            await self._set_job_status(job, "quarantined", document_id=doc.id,
                                       error=f"quarantine_notice_publish_failed: {type(exc).__name__}")
            await self.db.commit()

    async def release_masked(self, doc: RawDocument, decided_by: str) -> bool:
        """Admin approved: re-parse the original, mask every C4 span, store and index ONLY the
        masked copy. Returns False (document stays quarantined) if any C4 survives masking."""
        if doc.status != "quarantined":
            return False
        data = self.s3.download_bytes(doc.s3_key)
        file_type = _EXT_TO_PARSER.get("." + (doc.file_type or "").lower(), "html")
        parsed_text, raw_metadata, _tables, structure, hidden = self._parse(data, file_type, doc.s3_key)
        masked_text, _ = mask_c4(parsed_text)
        masked_structure = _mask_strings(structure)
        masked_meta = _mask_strings(raw_metadata)
        now = datetime.now(tz=timezone.utc)
        if detect_c4(_classification_text(masked_text, masked_structure, masked_meta)):
            doc.quarantine_decision, doc.quarantine_decided_by = "release_failed", decided_by
            doc.quarantine_decided_at = now
            QUARANTINE_DECISIONS_TOTAL.labels(decision="release_failed").inc()
            await self.db.commit()
            logger.error("quarantine_release_failed_c4_remains", document_id=str(doc.id))
            return False
        doc.parsed_text = masked_text
        doc.structure_json = masked_structure or None
        doc.metadata_json = {**(doc.metadata_json or {}), **masked_meta, "c4_masked": True}
        doc.status = "parsed"
        flags = content_flags(hidden, masked=True)
        doc.content_flags_json = flags
        doc.quarantine_decision, doc.quarantine_decided_by, doc.quarantine_decided_at = "released_masked", decided_by, now
        await self.db.commit()   # commit BEFORE the indexing event (consumers load the row by id)
        QUARANTINE_DECISIONS_TOTAL.labels(decision="released_masked").inc()
        event = IngestionRawEvent(document_id=doc.id, tenant_id=str(doc.tenant_id), source_type=doc.source_type,
                                  source_ref=doc.source_ref, s3_key=doc.s3_key, file_type=file_type)
        await asyncio.to_thread(kafka_producer.publish, KafkaTopic.INGESTION_RAW, event, str(doc.id))
        logger.info("quarantine_released_masked", document_id=str(doc.id))
        if flags:
            record_hidden_text_metrics(flags)
            await self._request_hidden_text_review(doc, flags, None)
        return True

    # ------------------------------------------------------------------ hidden text (F02-T06)
    async def _request_hidden_text_review(self, doc: RawDocument, flags: dict, job) -> None:
        """Route the document to human review (approval guard-review consumer). Content-free:
        reason codes only. A publish failure is recorded on the job (the flags stay on the row)."""
        event = GuardReviewRequestedEvent(
            tenant_id=str(doc.tenant_id), entity_type="raw_document", entity_id=doc.id,
            purpose=HIDDEN_TEXT_PURPOSE, codes=review_codes(flags), requested_by="vcos-ingestion",
        )
        try:
            await asyncio.to_thread(kafka_producer.publish, KafkaTopic.GUARD_REVIEW_REQUESTED, event, str(doc.id))
            logger.warning("hidden_text_review_requested", document_id=str(doc.id), codes=",".join(event.codes))
        except Exception as exc:  # noqa: BLE001 - visible on the job; flags remain on the document
            logger.error("hidden_text_review_publish_failed", document_id=str(doc.id),
                         error_type=type(exc).__name__)
            if job is not None:
                job.error = f"hidden_text_review_publish_failed: {type(exc).__name__}"
                await self.db.commit()

    async def keep_quarantined(self, doc: RawDocument, decided_by: str) -> None:
        if doc.status != "quarantined" or doc.quarantine_decision == "kept":
            return
        doc.quarantine_decision, doc.quarantine_decided_by = "kept", decided_by
        doc.quarantine_decided_at = datetime.now(tz=timezone.utc)
        QUARANTINE_DECISIONS_TOTAL.labels(decision="kept").inc()
        await self.db.commit()

    async def _publish_dead_letter(self, job: IngestionJob, tenant_id, source_type: str,
                                   source_ref: str, s3_key: str, exc: Exception) -> None:
        """Dead-letter a failed ingestion (SYS-T14: the old event set document_id="" on a
        UUID field, so it failed validation and nothing was ever dead-lettered)."""
        event = DeadLetterEvent(
            source_topic=str(KafkaTopic.INGESTION_RAW),
            reason="ingestion_failed",
            tenant_id=str(tenant_id),
            error_type=type(exc).__name__,
            payload={"job_id": str(job.id) if getattr(job, "id", None) else None,
                     "s3_key": s3_key, "source_type": source_type, "source_ref": source_ref},
        )
        try:
            await asyncio.to_thread(kafka_producer.publish, KafkaTopic.INGESTION_DEADLETTER, event)
        except Exception as dlq_exc:  # noqa: BLE001 — the job row already records the failure
            logger.error("ingestion_dead_letter_failed", error_type=type(dlq_exc).__name__)

    async def _set_job_status(
        self,
        job: IngestionJob,
        status: str,
        error: Optional[str] = None,
        document_id: Optional[uuid.UUID] = None,
    ) -> None:
        job.status = status
        now = datetime.now(tz=timezone.utc)
        if status == "running":
            job.started_at = now
        elif status in ("completed", "failed", "skipped_duplicate", "publish_failed", "quarantined",
                        "rejected_malware", "scan_unavailable"):
            job.completed_at = now
        if error:
            job.error = error
        if document_id:
            job.document_id = document_id
        await self.db.flush()


def _classification_text(parsed_text: str, structure: dict, raw_metadata: dict,
                         hidden: HiddenText | None = None) -> str:
    """Everything that would be stored or indexed: text, parser structure (slides, notes,
    tables) and metadata (email headers, titles) — plus hidden text, which is never stored but
    whose C4 data still makes the document C4."""
    return "\n".join([parsed_text or "", json.dumps(structure or {}, ensure_ascii=False, default=str),
                      json.dumps(raw_metadata or {}, ensure_ascii=False, default=str),
                      *(hidden.spans if hidden else [])])


def content_flags(hidden: HiddenText, *, masked: bool = False) -> dict | None:
    """Content-free record of hidden text: kinds + counts, whether it was removed, and the
    injection codes found IN the hidden text (F02-NR-03). None when nothing was hidden."""
    if not hidden:
        return None
    spans = " ".join(hidden.spans)
    if masked:
        spans = mask_c4(spans)[0]
    return {
        "hidden_text": dict(sorted(hidden.counts.items())),
        "hidden_text_removed": hidden.removed,
        "hidden_injection": dict(sorted(detect_injection(spans).counts.items())) if spans else {},
    }


def review_codes(flags: dict) -> list[str]:
    codes = [f"hidden_text:{kind}" for kind in flags.get("hidden_text", {})]
    codes += [f"hidden_injection:{code}" for code in flags.get("hidden_injection", {})]
    if not flags.get("hidden_text_removed", True):
        codes.append("hidden_text:kept")
    return codes


def record_hidden_text_metrics(flags: dict) -> None:
    for kind, n in flags.get("hidden_text", {}).items():
        GUARD_FINDINGS_TOTAL.labels(purpose=HIDDEN_TEXT_PURPOSE, guard="hidden_text", code=kind).inc(n)
    for code, n in flags.get("hidden_injection", {}).items():
        GUARD_FINDINGS_TOTAL.labels(purpose=HIDDEN_TEXT_PURPOSE, guard="injection", code=code).inc(n)


def _mask_strings(value):
    """mask_c4 applied to every string in a nested dict/list structure."""
    if isinstance(value, str):
        return mask_c4(value)[0]
    if isinstance(value, list):
        return [_mask_strings(v) for v in value]
    if isinstance(value, dict):
        return {k: _mask_strings(v) for k, v in value.items()}
    return value
