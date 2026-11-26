# F27 Document-Type-Aware Ingestion and Chunking — Tasks

**Status:** Draft v0.1 (2026-11-15). "Done" only with evidence (rule R-EV-05).

| ID | Task | Requirements | Tests / proof | Agent | Depends | Status |
|---|---|---|---|---|---|---|
| F27-T01 | Add `doc_type`, `doc_type_confidence`, `classifier_version`, `sensitivity`, `structure_json` to `raw_documents` (model + Alembic migration); ingestion writes them | NR-01 | migration upgrade/downgrade on test DB; the RAG consumer's `SELECT` succeeds | implementer | F01-T02 | Done 2026-11-15 (EVAL below) |
| F27-T02 | `shared/documents/types.py` doc-type enum + profiles; use it in ingestion classifier output and the RAG chunker map (fixes `financial_model` vs `financial`) | NR-02 | every type maps to a chunker (test) | implementer | — | Done 2026-11-15 (EVAL below) |
| F27-T03 | Persist parser structure (slides, sheets/tables, pages) in `structure_json`; RAG consumer reads it | NR-03 | PPTX fixture → slide chunks with slide numbers | implementer | T01 | Done 2026-11-15 (EVAL below) |
| F27-T04 | Fix RAG consumer query (`services/rag/app/consumers/ingestion_consumer.py:134`) to the real columns; integration test against migrated Postgres | NR-01 | consumer test passes on the F01-T02 test DB | implementer | T01 | Done 2026-11-15 (EVAL below) |
| F27-T05 | Verify PDF parser layout data; PDF-deck detection (page = slide) | NR-04 | synthetic PDF deck fixture | implementer | T02 | Not started |
| F27-T06 | Classifier for the approved taxonomy (rules + confidence; F19 `classification` fallback) | NR-05 | golden-set accuracy recorded | implementer | T02, taxonomy decision | Not started |
| F27-T07 | User type override → re-chunk + audit | NR-06 | override test | implementer | T06, T16 | Not started |
| F27-T08 | Clause chunker (term sheets, agreements, contracts, legal corporate) | NR-07, NR-08 | no split clause; clause-path locators | implementer | T02 | Not started |
| F27-T09 | Statement chunker (financial statements) + table chunker period/unit metadata | NR-07, NR-08 | boundary + metadata tests | implementer | T02 | Not started |
| F27-T10 | Resume chunker (entry-level chunks, contact fields excluded) | NR-07, NR-09 | no split entry; no contact data in chunks | implementer | T02 | Not started |
| F27-T11 | Email/investor-update chunker (per message, quotes stripped) | NR-07 | fixture tests | implementer | T02 | Not started |
| F27-T12 | Hierarchical (parent–child) chunker for long reports; slide chunker PDF-page mode | NR-07, NR-08 | retrieval returns child + parent context | implementer | T05 | Not started |
| F27-T13 | C3 tagging + redaction for resume and cap_table; F19 routing excludes C3 where not needed | NR-09 | redaction + routing tests | implementer | F02-T05, F19-T03 | Not started |
| F27-T14 | Injection scan over every structural element (notes, hidden text) | NR-10 | injection fixture per type | implementer | F02-T06 | Not started |
| F27-T15 | Synthetic golden set per type + per-type retrieval metrics via eval service | NR-11 | metrics table in `docs/testing/TEST_RESULTS.md` | evaluator | T06–T12 | Not started |
| F27-T16 | Atomic re-index across Postgres, Qdrant, BM25 | NR-12 | no stale chunks after re-index | implementer | T03 | Not started |

## Evaluation records

### EVAL F27-T01…T04 — 2026-11-15
- Agent: Claude Code (implementer) · Approver: pending
- Changes:
  - **T02** `shared/documents/types.py` — `DocType` enum (`pitch_deck, financial_model, legal, report, memo, email, document`), `normalize_doc_type` (legacy `financial` → `financial_model`; unknown → `document`), `CLASSIFIER_VERSION`, `DEFAULT_SENSITIVITY`. RAG `_CHUNKER_MAP` keyed by `DocType`; new `select_chunking()` gives slide/table chunkers their structure only when present and otherwise falls back to the paragraph chunker (previously the raw text **string** went to the slide/table chunker). Retrieval `doc_types` filters and the manual index endpoint normalise types; table-chunk metadata uses the passed type.
  - **T01** `RawDocument` + ingestion migration `20261115_656894a4bd3f`: `doc_type` (NOT NULL, default `document`), `doc_type_confidence`, `classifier_version`, `sensitivity` (NOT NULL, default `confidential`), `structure_json`. Classifier now returns a confidence (extension 0.9 · keywords 0.55–0.85 · fallback 0.3); ingestion writes all five.
  - **T03** ingestion persists structure: PPTX slides (number, title, text, speaker notes), XLSX sheets as tables + sheet names, CSV as one table with header, PDF/DOCX tables, PDF page count. Slide chunks include speaker notes.
  - **T04** RAG consumer query reads the real columns (`doc_type, parsed_text, metadata_json, structure_json, sensitivity`) via `fetch_raw_document`; `build_parsed_content` takes slides/tables from `structure_json` (falls back to `metadata_json`).
- Tests added: `shared/tests/test_document_types.py`, `services/rag/tests/unit/test_chunker_selection.py`, `services/ingestion/tests/unit/test_document_classification_storage.py` (real PPTX/XLSX/CSV built in memory, run through `IngestionService`), `services/rag/tests/integration/test_consumer_raw_documents_db.py` (real Postgres).
- Commands run:
  - ingestion `alembic upgrade head` on test DB → `656894a4bd3f (head)`; the previously failing query now returns `(0 rows)` instead of `ERROR: column "doc_type" does not exist`
  - `tools/db/verify_migrations.ps1` (fresh DB, all 13 services incl. new migration) → **7/7 PASS** (incl. `alembic check` — no drift between models and migrations)
  - rag `pytest tests/integration/test_consumer_raw_documents_db.py` with `VCOS_TEST_DATABASE_URL` → **3 passed** (query on migrated schema returns type + tables; other tenant gets nothing; consumer calls `index_document` with `financial_model` + tables)
  - full suites: shared 43, ingestion 71, rag unit 67, iam 40, eval 47, agent-runtime 40 + 4 → **all passed**
- Not covered: a live Kafka round trip (ingestion publish → consumer thread) — needs Kafka and SYS-T14's publish fix; PDF decks still classify as `document` unless keywords match (T05).
- Result: **PASS** for T01–T04 as specified.
