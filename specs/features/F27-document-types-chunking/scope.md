# F27 Document-Type-Aware Ingestion and Chunking — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P1 (bug fixes T01–T04) / P2 (taxonomy + chunkers)
**Origin:** user requirement 2026-11-15 — startup documents include pitch decks (PPT/PDF), revenue and fundraising documents, term sheets, co-founder resumes and many others, each needing a suitable chunking strategy.

## Problem (as built — verified 2026-11-15)
1. **RAG indexing from Kafka never works.** The RAG consumer selects `doc_type` and `sensitivity` from `raw_documents` [code: services/rag/app/consumers/ingestion_consumer.py:134], but that table has neither column [code: services/ingestion/app/models/raw_document.py:10-18]. Run against the migrated schema: `ERROR: column "doc_type" does not exist` [test: psql on F01-T02 test DB, 2026-11-15].
2. **Type vocabularies disagree.** Ingestion classifies `pitch_deck`, `financial_model`, `legal`, `report`, `email`, `document` [code: services/ingestion/app/core/metadata_extractor.py:41-77]; RAG maps `pitch_deck`, `financial`, `legal`, `memo`, `report` to chunkers [code: services/rag/app/core/rag_service.py:26-32]. `financial_model` ≠ `financial`, so spreadsheets fall to the paragraph chunker; `memo` is never produced.
3. **Structure is lost.** The PPTX parser produces per-slide records [code: services/ingestion/app/core/parsers/pptx_parser.py:14-70], but ingestion persists only text plus a few metadata fields (`tables_count`, title…) [code: services/ingestion/app/core/ingestion_service.py:175-195]; the RAG consumer looks for `slides`/`tables` in `metadata_json` [code: services/rag/app/consumers/ingestion_consumer.py:165-168], which are never written. Slide and table chunkers therefore never get structured input via the pipeline.
4. **PDF pitch decks** (the most common deck format) map to `document` by extension [code: metadata_extractor.py:64] unless keywords happen to match; there is no page-as-slide handling.
5. **Missing types:** no term sheet, SAFE/convertible note, cap table, financial statements, KPI/revenue export, investor update, co-founder resume/CV, customer contract/LOI, data-room index. "term sheet" is a keyword of both `pitch_deck` and `legal` [code: metadata_extractor.py:44, 52].
6. Existing chunkers: slide, table, section, paragraph [code: services/rag/app/core/chunkers/]; paragraph overlap cap fixed in SYS-T17.

## In scope
- Fix problems 1–4 first (T01–T04).
- A startup-document taxonomy (requirements §2) with a parser + chunker + metadata profile per type.
- Content-based classification with confidence and user override.
- Per-type data-class handling: resumes and cap tables contain personal data (C3).
- Per-type retrieval evaluation.

## Out of scope
OCR for scanned/screenshot documents (F11); external enrichment of resumes (no LinkedIn — ADR-5); legal interpretation of term sheets (extraction only).

## Acceptance gate (G5)
Pipeline test: upload → Kafka → RAG index works for every type; chunk-boundary tests per type; per-type retrieval metrics recorded against a synthetic golden set.
