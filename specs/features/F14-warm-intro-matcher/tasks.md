# F14 Investor-Fit Suggestions — Tasks

**Status:** v0.2 (2026-11-23) · all **Not started**. Re-scoped: v0.1 tasks for VC-published profiles and the in-platform intro flow are withdrawn (product principle 6).

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F14-T01 | Owner confirms public investor reference data is allowed | — | decision record | human | — |
| F14-T02 | Investor reference data model + public-source ingestion job (source, date per field) | NR-01 | provenance tests | implementer | T01, F16-T02 |
| F14-T03 | Data-boundary enforcement + tests (no VC-tenant reads, no outbound path) | NR-02, NR-03 | boundary + route-inventory tests | implementer | F01-T05 |
| F14-T04 | Matcher + explanations | NR-04 | coverage test | implementer | T02 |
| F14-T06 | Fairness/feature review in F21 risk register | NR-06 | review record | scope-steward | T04, F21-T12 |
| F14-T07 | Entitlement check | NR-07 | quota test | implementer | F06-T03 |
| ~~F14-T05~~ | ~~Intro request flow with double consent~~ — withdrawn 2026-11-23 | ~~NR-05~~ | — | — | — |
