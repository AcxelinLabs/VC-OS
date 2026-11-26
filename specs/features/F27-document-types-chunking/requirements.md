# F27 Document-Type-Aware Ingestion and Chunking — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F27-PR-01 | Ingest any format; parse, classify, index automatically | [doc: docs/CUSTOMER_PRESENTATION.md Slide 4 #1] | Partial — parsing works; classification coarse; indexing via Kafka broken | scope.md problems 1–5 |
| F27-PR-02 | Chunkers per document type (slide, table, section, paragraph) | RAG service | Implemented as code; not reached with structure via pipeline | [code: services/rag/app/core/rag_service.py:26-32] |
| F27-PR-03 | Citations to page/slide | Slide 4 #3 | Implemented in citation builder; depends on locator metadata the pipeline does not carry | [doc: docs/GAP_ANALYSIS.md §E] |

## 2. Startup-document taxonomy (proposed — owner to approve)
| Type id | Examples | Typical formats | Data class | Chunking strategy |
|---|---|---|---|---|
| `pitch_deck` | investor deck, board deck | PPTX, PDF (landscape pages), Keynote export | C2 | **slide**: one chunk per slide incl. title + speaker notes; tiny slides merged with neighbour; locator = slide number |
| `one_pager` | executive summary, teaser | PDF, DOCX | C2 | **section** with heading path; whole doc if short |
| `financial_model` | projections, unit economics | XLSX, CSV | C2 | **table**: per sheet → row blocks with repeated header; period/unit metadata; never split a row |
| `financial_statements` | P&L, balance sheet, cash flow | PDF, XLSX | C2 | **statement**: line items grouped by statement and period |
| `kpi_report` | MRR/ARR export, revenue report, cohort table | CSV, XLSX, PDF | C2 | **table** (as above) + summary chunk of headline metrics |
| `cap_table` | ownership table, option pool | XLSX, CSV, PDF | **C3** (named holders) | **table**; holder names/emails redacted before embedding unless the task needs them (F02) |
| `term_sheet` | priced round / SAFE term sheet | PDF, DOCX | C2 | **clause**: numbered clauses (1, 1.1, (a)) with heading path and defined terms; never split a clause |
| `investment_agreement` | SAFE, convertible note, SPA, shareholder agreement | PDF, DOCX | C2 | **clause** (as above); parent–child: clause chunk + section parent |
| `customer_contract` | MSA, LOI, pilot agreement | PDF, DOCX | C2 | **clause** |
| `resume` | co-founder / team CV, bio | PDF, DOCX | **C3** | **resume-entry**: one chunk per role/education entry + skills chunk; contact details (email, phone, address) never embedded |
| `investor_update` | monthly/quarterly update | email, PDF | C2 | **email/section**: per message; quoted history removed; KPI tables as table chunks |
| `market_research` | industry report, competitor analysis | PDF, HTML | C1–C2 | **hierarchical**: small chunks for retrieval + parent section for context |
| `data_room_index` | list of diligence documents | XLSX, PDF | C2 | **table** (one row = one document reference) |
| `legal_corporate` | incorporation, bylaws, IP assignment | PDF | C2 | **clause** |
| `other` | anything unclassified | any | C2 default | **paragraph** fallback (token budget + capped overlap, SYS-T17) |

## 3. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F27-NR-01 | THE SYSTEM SHALL persist each document's `doc_type`, classification confidence, classifier version and sensitivity as columns of `raw_documents` (migration). | Migration + model test; the RAG consumer query succeeds on the migrated schema |
| F27-NR-02 | THE SYSTEM SHALL use one shared doc-type vocabulary (enum in `shared/`) in ingestion, RAG and every consumer. | Test: every ingestion type maps to a chunker; no unmapped type |
| F27-NR-03 | WHEN a document is parsed, THE SYSTEM SHALL persist its structure (slides, pages, sheets/tables, sections/clauses) so RAG chunkers receive it. | Pipeline test: PPTX → slide chunks with slide numbers |
| F27-NR-04 | WHEN a PDF has deck-like pages (landscape, low words per page, slide-style layout), THE SYSTEM SHALL classify it as `pitch_deck` and treat each page as a slide. | Fixture test with a synthetic PDF deck |
| F27-NR-05 | THE SYSTEM SHALL classify documents into the §2 taxonomy using content rules plus, if confidence is low, an LLM classification task via the F19 gateway; and SHALL record the method and confidence. | Classification accuracy on the golden set recorded; low-confidence path tested |
| F27-NR-06 | WHERE a user corrects a document's type, THE SYSTEM SHALL re-chunk and re-index that document and keep the correction in an audit record. | Override test |
| F27-NR-07 | THE SYSTEM SHALL chunk each type with its §2 strategy and SHALL NOT split a table row, a legal clause, a resume entry or a slide across chunks. | Boundary tests per strategy |
| F27-NR-08 | Every chunk SHALL carry `tenant_id`, `doc_type`, a locator (slide / page / sheet+row range / clause path / entry index), and where relevant period and unit. | Metadata completeness test |
| F27-NR-09 | WHEN the type is `resume` or `cap_table`, THE SYSTEM SHALL mark chunks as C3, redact contact details before embedding, and exclude them from tasks that do not need personal data (F02/F19). | Redaction + routing tests |
| F27-NR-10 | Content of every type SHALL be treated as untrusted (F02), including speaker notes and hidden text. | Injection fixture per type |
| F27-NR-11 | THE SYSTEM SHALL measure retrieval quality per document type on a synthetic golden set (eval service) and record the results. | Per-type metrics table in TEST_RESULTS |
| F27-NR-12 | Re-chunking a document SHALL replace its previous chunks atomically in Postgres, Qdrant and the BM25 index. | Re-index test |

## 4. Open items
- `[DECISION NEEDED]` Final taxonomy and which types are in the first release.
- `[DECISION NEEDED]` Whether LLM classification may see the first pages of C3 documents (resumes) — or only local models (F19 policy).
- `[UNVERIFIED]` What the PDF parser exposes for page orientation and layout (needed for NR-04) — T05 verifies.
