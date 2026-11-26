# F24 Report Export and Data-Room Pack — Design

**Status:** v0.2 (2026-11-23) · re-scoped · **Gate:** G2 not yet approved

| Component | Design |
|---|---|
| Export request | `POST /v1/exports` (startup tenant, founder roles) with the selected artifact ids; validated against the caller's tenant (RLS) |
| Rendering | PDF/Markdown via the F07 export renderer (`services/memo/app/core/export.py`) + watermark; ZIP pack with an index |
| Delivery | short-lived presigned GET to the signed-in founder only (`generate_presigned_get` [code: services/ingestion/app/core/s3_client.py]) |
| Audit | `export_record` (tenant-scoped: time, artifact ids, format) |
| Withdrawn (v0.1) | `share_link` model and public `GET /s/{token}` endpoint (VC-OS-served links) |

**Threats:** over-exporting (explicit artifact list), cross-tenant artifact ids (RLS + 404), hidden metadata leaking ids/prompts (metadata scrub test), any public endpoint (route inventory).

**Traceability:** NR-01 → T02 · NR-02 → T04 · NR-03 → T03 · NR-04 → T02, T07 · NR-06 → T05
