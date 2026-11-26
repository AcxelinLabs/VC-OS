# F13 Continuous Risk Scanning — Tasks

**Status:** Draft v0.1 (2026-11-15) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F13-T01 | Verify risk service entry points and adverse-event detector inputs | PR-02, PR-03 | evidence note | evidence-auditor | — |
| F13-T02 | Schedule model + migration (RLS) | NR-01 | tests | implementer | F01-T02, F01-T05 |
| F13-T03 | Scheduler producer + tenant-context consumer | NR-01 | TC-GAP-D8-01 | implementer | T02, F01-T08 |
| F13-T04 | Finding fingerprint, dedup, dismissal | NR-02, NR-07 | TC-GAP-D8-02; dismissal test | implementer | T03 |
| F13-T05 | Alerts on new findings | NR-03 | TC-GAP-D8-03 | implementer | T04 |
| F13-T06 | Sources on findings; personal-data minimisation | NR-04, NR-05 | tests | implementer | T04 |
| F13-T07 | Budget check | NR-06 | test | implementer | F19-T04 |
