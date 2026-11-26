# F11 Connectors and OCR — Tasks

**Status:** Draft v0.1 (2026-11-15) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F11-T01 | Verify parser libraries expose font size/colour; confirm connector schema | NR-06 | evidence note | evidence-auditor | — |
| F11-T02 | OAuth flow + encrypted per-tenant token store | NR-01 | scope/storage tests | implementer | F01-T05 |
| F11-T03 | Gmail connector + dedup | NR-02, NR-03 | TC-GAP-D1-01, 03 | implementer | T02 |
| F11-T04 | Drive connector + scheduler jobs | NR-02 | TC-GAP-D1-02 | implementer | T02, F01-T08 |
| F11-T05 | Image OCR parser | NR-04, NR-05 | TC-GAP-D1-04/05 | implementer | OCR decision |
| F11-T06 | Hidden-text hook to F02 | NR-06 | hook test | implementer | T01, F02-T06 |
| F11-T07 | Untrusted handling + log hygiene | NR-07, NR-08 | tests | implementer | F02-T06 |
