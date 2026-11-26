# F26 Cross-Document Consistency — Tasks

**Status:** Draft v0.1 (2026-11-15) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F26-T01 | Synthetic golden set with planted contradictions | NR-03 | dataset committed | evaluator | — |
| F26-T02 | Claim extractor with verified quotes, guarded | NR-01, NR-06, NR-07 | extraction tests | implementer | F02-T06, F19-T04 |
| F26-T03 | Unit/period normaliser | NR-02 | tests | implementer | — |
| F26-T04 | Comparator + flags (RLS) | NR-03, NR-04 | recall/precision run | implementer | T02, T03, F01-T05 |
| F26-T05 | Version-to-version diff | NR-05 | test | implementer | T04 |
| F26-T06 | Risk-view UI + memo hand-off | — | E2E | implementer | T04 |
