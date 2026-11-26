# F09 Agent Human Checkpoints — Tasks

**Status:** Draft v0.1 (2026-11-15) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F09-T01 | Verify how the current engine persists workflow/step state | PR-01 | evidence note | evidence-auditor | — |
| F09-T02 | Checkpoint policy config + loader | NR-01 | config tests | implementer | — |
| F09-T03 | Pause + approval request | NR-02 | TC-GAP-D5-01 | implementer | T02, F20-T07, F08-T04 |
| F09-T04 | Resume / reject with tenant + role checks | NR-03, NR-04, NR-07 | TC-GAP-D5-02/03 | implementer | T03 |
| F09-T05 | Timeout escalation | NR-05 | timeout test | implementer | T04 |
| F09-T06 | Regression for checkpoint-free workflows | NR-06 | TC-GAP-D5-04 | evaluator | T04 |
