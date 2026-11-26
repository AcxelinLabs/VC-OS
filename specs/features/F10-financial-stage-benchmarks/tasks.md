# F10 Financial Benchmarks — Tasks

**Status:** Draft v0.1 (2026-11-15) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F10-T01 | Data-source decision record (licence permits this use) | NR-01, NR-06 | approved record | human | — |
| F10-T02 | `stage_benchmark` table in reference area | NR-01 | schema tests | implementer | F16-T02 |
| F10-T03 | Loader with validation + dataset registration | NR-05, NR-06 | loader tests | implementer | T01, T02, F21-T09 |
| F10-T04 | Detector lookup + labelled fallback | NR-02, NR-03 | TC-GAP-D6-01/02; 9 existing tests | implementer | T02 |
| F10-T05 | Source/date in API and UI | NR-04 | API test | implementer | T04 |
