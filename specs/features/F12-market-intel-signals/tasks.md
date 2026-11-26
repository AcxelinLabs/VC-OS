# F12 Market-Intel Signals — Tasks

**Status:** Draft v0.1 (2026-11-15) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F12-T01 | Verify GitHub/HN API endpoints, rate limits and terms of use | NR-07 | evidence note | evidence-auditor | — |
| F12-T02 | GitHub signal client + org mapping | NR-01 | TC-GAP-D7-01 | implementer | T01 |
| F12-T03 | HN signal client | NR-02 | TC-GAP-D7-03 | implementer | T01 |
| F12-T04 | Report integration, unavailable markers, heuristic labels, untrusted handling | NR-03, NR-04, NR-06 | TC-GAP-D7-02 | implementer | T02, T03, F02-T06 |
| F12-T05 | Tenant-scoped caching | NR-05 | isolation test | implementer | T04 |
