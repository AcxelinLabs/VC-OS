# F11 Connectors and OCR — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

| Component | Design |
|---|---|
| Connectors | `services/ingestion/app/core/connectors/{gmail,gdrive}.py`; OAuth flow via tenant admin; token store encrypted, tenant-scoped (RLS) |
| Scheduler | per-tenant cron entries producing sync jobs on Kafka; job runs in the tenant's context (F01-NR-08) |
| OCR | `parsers/image_parser.py` — Tesseract in the ingestion image (adds `tesseract-ocr`) or vision model via F19 `[DECISION NEEDED]` |
| Hidden-text hook | PDF/PPTX parsers expose font size/colour metadata where the libraries allow `[UNVERIFIED]` |

**Threats:** over-broad OAuth scopes (read-only), token theft (encryption, tenant scoping), malicious files (type checks; AV `[DECISION NEEDED]`), injection via email content (F02), PII in logs (NR-08).

**Traceability:** NR-01 → T02 · NR-02, 03 → T03, T04 · NR-04, 05 → T05 · NR-06 → T06 · NR-07, 08 → T07
