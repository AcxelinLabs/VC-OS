# F25 Batch / Cohort Screening — Tasks

**Status:** Draft v0.1 (2026-11-15) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F25-T01 | Verify scorecard template API and scoring entry points | PR-01 | evidence note | evidence-auditor | — |
| F25-T02 | Cohort model (RLS) + per-deck jobs + progress | NR-01 | batch test | implementer | F01-T05 |
| F25-T03 | Cost estimate + confirmation | NR-02 | estimate test | implementer | F19-T02 |
| F25-T04 | Thesis profile → weights/filters with explanations | NR-03 | thesis tests | implementer | T01 |
| F25-T05 | Parity + injection + no auto-reject | NR-04, NR-06, NR-07 | tests | evaluator | T02, F02-T06 |
| F25-T06 | Cohort report + export | NR-05 | report test | implementer | F07-T05 |
