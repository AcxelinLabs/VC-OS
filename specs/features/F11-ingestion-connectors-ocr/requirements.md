# F11 Connectors and OCR — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F11-PR-01 | Email-forward and Drive intake | [doc: docs/CUSTOMER_PRESENTATION.md Slide 4 #1] | Not implemented (records only) | [doc: docs/GAP_ANALYSIS.md §D1] |
| F11-PR-02 | Screenshot ingestion | Slide 4 #1 | Not implemented | §D1 |
| F11-PR-03 | Ingestion scheduler | Slide 4 #1; [doc: docs/AWS_DEPLOYMENT.md §3 A4] | Not implemented | §D1 |
| F11-PR-04 | Multi-format parsing | Slide 4 #1 | Implemented (9 formats) | §D1 |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F11-NR-01 | WHEN a tenant admin connects Gmail or Drive, THE SYSTEM SHALL request read-only scopes and store tokens encrypted per tenant. | Scope + storage tests |
| F11-NR-02 | WHEN a sync runs, THE SYSTEM SHALL ingest new attachments/files into that tenant only, with dedup. | TC-GAP-D1-01/02 |
| F11-NR-03 | IF credentials are revoked or invalid, THEN THE SYSTEM SHALL mark the job failed with a credential reason and create no partial document. | TC-GAP-D1-03 |
| F11-NR-04 | WHEN an image is uploaded, THE SYSTEM SHALL extract text by OCR and index it like other documents. | TC-GAP-D1-04 (>90% word accuracy on fixture) |
| F11-NR-05 | IF an image has no legible text, THEN the job SHALL succeed with empty text. | TC-GAP-D1-05 |
| F11-NR-06 | Parsers SHALL report hidden text (e.g. very small or background-coloured fonts) to F02 injection detection. | Parser hook test |
| F11-NR-07 | All connector-sourced content SHALL be treated as untrusted (F02-NR-02). | Prompt-builder test |
| F11-NR-08 | Connector logs SHALL contain ids and status only — no subjects, senders or content. | Log test |
