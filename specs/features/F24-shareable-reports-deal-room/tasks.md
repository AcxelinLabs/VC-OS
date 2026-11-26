# F24 Report Export and Data-Room Pack — Tasks

**Status:** v0.2 (2026-11-23) · all **Not started**. Re-scoped: v0.1 share-link tasks withdrawn (product principle 6).

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F24-T01 | Verify presign GET and the F07 export renderer for founder artifacts | NR-06 | evidence note | evidence-auditor | — |
| F24-T02 | Export request with tenant/scope check (RLS) | NR-01, NR-04 | scope + cross-tenant tests | implementer | F01-T05 |
| F24-T03 | Export audit record (content-free) | NR-03 | test | implementer | T02 |
| F24-T04 | Watermark + metadata scrub (PDF/Markdown/ZIP) | NR-02 | render + metadata tests | implementer | F07-T05 |
| F24-T05 | Presigned delivery to the signed-in founder | NR-06 | presign test | implementer | F17-T07 |
| F24-T06 | Startup UI + E2E | — | E2E | implementer | F04-T09 |
| F24-T07 | Route inventory: no public or cross-tenant export endpoint | NR-04 | inventory test | evaluator | T02 |
