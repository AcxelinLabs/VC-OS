# F31 Founder ↔ VC Exchange Outside VC-OS — Tasks

**Status:** Draft v0.1 (2026-11-23) · all **Not built** · gates G1–G3 pending.

| ID | Task | Requirements | Tests / proof | Depends |
|---|---|---|---|---|
| F31-T01 | Cross-class isolation suite (startup ↔ VC) over Postgres, Qdrant, Neo4j, Redis, object store, Kafka events, prompts, agent tools; route/event/tool inventory | NR-01, NR-08 | suite on real stores: 0 cross-tenant items | F01, F02 |
| F31-T02 | VC upload label "received from founder" (UI + API; no startup reference) | NR-02 | ingestion test + Playwright | F30-T14 |
| F31-T03 | Feedback e-mail composer (VC): optional AI draft from own-tenant evaluation via F19/F02; explicit send; content-free audit | NR-03…05 | draft-context + canary tests; **real** send via SMTP/SES | F19, F02, F29 D4 (credentials from the owner) |
| F31-T04 | Founder "investor feedback" document (upload .eml/PDF or paste) | NR-06 | startup-tenant ingestion + injection tests | F04 |
| F31-T05 | F05 answer preparation / deck improvement uses own feedback documents | NR-07 | F05 test, no VC-tenant reads | F05 |
| F31-T06 | Metrics, alerts (refused cross-tenant requests, e-mail send failures) | NR-05, NR-08 | promtool + real Prometheus | F21 |
