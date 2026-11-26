# F15 Practice Mode — Tasks

**Status:** Draft v0.1 (2026-11-15) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F15-T01 | Curated question categories + scoring rubric (owner-approved) | NR-02, NR-03 | approved docs | scope-steward | — |
| F15-T02 | Practice-interviewer graph + F19 Pro rule + limits | NR-01, NR-07 | plan + limit tests | implementer | F20-T02, F19-T03 |
| F15-T03 | Context loader (own deck + categories only) | NR-02 | context test | implementer | T02 |
| F15-T04 | Answer scoring with explanations | NR-03 | rubric coverage | implementer | T01, T02 |
| F15-T05 | Guard content (no impersonation, disclaimer, injection) | NR-04, NR-05 | suites | implementer | F02-T06 |
| F15-T06 | Session storage, retention, delete | NR-06 | isolation + deletion tests | implementer | F01-T05 |
| F15-T07 | Chat UI + E2E | — | E2E | implementer | F04-T09 |
