# F27 Document-Type-Aware Ingestion and Chunking — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

## 1. Pipeline after F27
```
upload / connector
  → ingestion: detect format → parser (pdf, pptx, docx, xlsx, csv, html, email)
      → StructuredDocument {pages | slides | sheets/tables | sections/clauses | messages}
  → classifier: rules (filename, extension, layout, keywords) → confidence
      → if confidence < threshold: F19 task "classification" (local model for C3)
  → persist raw_documents: parsed_text, structure_json, doc_type, doc_type_confidence,
      classifier_version, sensitivity
  → Kafka vc.ingestion.raw {document_id, tenant_id, doc_type}
  → rag consumer: load row (columns now exist) → ChunkerRegistry[doc_type] → chunks with locators
      → F02 guards (C3 redaction for resume/cap_table) → embed (tenant-scoped cache) → Qdrant + Postgres + BM25
```

## 2. Components
| Component | Location | Notes |
|---|---|---|
| `DocType` enum + `TYPE_PROFILES` (parser, chunker, data class, metadata fields) | `shared/documents/types.py` | single vocabulary (NR-02) |
| Structured parse output | ingestion parsers return `StructuredDocument`; PPTX already returns slides [code: pptx_parser.py:22-23] | persisted in new `structure_json` column |
| Classifier | `services/ingestion/app/core/classifier.py` | replaces keyword scoring in `metadata_extractor.py:_classify_type`; resolves the "term sheet" double-keyword ambiguity with weighted features |
| Chunker registry | `services/rag/app/core/chunkers/registry.py` | maps `DocType` → chunker; unmapped → paragraph, logged |
| New chunkers | `clause_chunker.py`, `statement_chunker.py`, `resume_chunker.py`, `email_chunker.py`, `hierarchical_chunker.py`; `slide_chunker` gains PDF-page mode | each with boundary tests |
| Migration | ingestion: add `doc_type`, `doc_type_confidence`, `classifier_version`, `sensitivity`, `structure_json` to `raw_documents` | Alembic (F01-T02 setup) |
| Re-index | `rag_service.reindex_document()` — delete + insert in one transaction, Qdrant delete-by-document then upsert | NR-12 |

## 3. Chunk metadata
`tenant_id, document_id, doc_type, chunk_type, locator{slide|page|sheet,row_start,row_end|clause_path|entry_index|message_index}, period, unit, data_class, contains_pii, classifier_version`

## 4. Threat model
| Threat | Mitigation |
|---|---|
| Resume/cap-table PII embedded and retrievable broadly | C3 tag, contact redaction before embedding, F19 routing excludes C3 from tasks that do not need it (NR-09) |
| Injection in speaker notes / hidden text | F02 scan on every structural element (NR-10) |
| Misclassification sends a C3 document through a C2 path | default to the stricter class when confidence is low |
| Stale chunks after reclassification | atomic re-index (NR-12) |

## 5. Traceability
NR-01 → T01 · NR-02 → T02 · NR-03 → T03 · NR-04 → T05 · NR-05, 06 → T06, T07 · NR-07, 08 → T08–T12 · NR-09 → T13 · NR-10 → T14 · NR-11 → T15 · NR-12 → T16 · problem 1 (consumer query) → T04
