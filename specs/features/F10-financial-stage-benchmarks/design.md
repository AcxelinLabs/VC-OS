# F10 Financial Benchmarks — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

| Component | Design |
|---|---|
| Table | `reference.stage_benchmark` in the platform-reference area defined by F16 (read-only policy for tenant roles) |
| Loader | offline job validating NR-05, registering the dataset version (F21) |
| Detector | `AnomalyDetector.detect(kpis, previous, context={stage, sector})` → benchmark lookup → fallback to constants with label |
| Output | anomaly result gains `basis: benchmark\|generic`, `source`, `as_of` |

**Threats:** unlicensed data (licence field mandatory), stale data (staleness flag), tenant data leakage into benchmarks (NR-06).

**Traceability:** NR-01, 05 → T02, T03 · NR-02, 03 → T04 · NR-04 → T05 · NR-06 → T03
