# F10 Financial Benchmarks — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F10-PR-01 | Flag anomalies vs. stage benchmarks | [claimed: docs/CUSTOMER_PRESENTATION.md Slide 4 #6] | Partial — fixed constants | [code: services/financial/app/core/anomaly_detector.py:15-19] |
| F10-PR-02 | Benchmark every KPI against funded companies at the founder's stage | Slide 8 #3 | Not implemented | [doc: docs/GAP_ANALYSIS.md §D6] |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F10-NR-01 | THE SYSTEM SHALL store benchmarks as {stage, sector, metric, p25, p50, p75, sample_size, source, licence, as_of} in platform reference data. | Schema tests |
| F10-NR-02 | WHEN evaluating a company, THE SYSTEM SHALL use the benchmark for its stage and sector. | TC-GAP-D6-01 |
| F10-NR-03 | IF no benchmark matches, THEN THE SYSTEM SHALL use the generic thresholds and label the result "generic threshold, not a benchmark". | TC-GAP-D6-02 |
| F10-NR-04 | Every comparison shown to users SHALL state the source and as-of date. | UI/API test |
| F10-NR-05 | THE SYSTEM SHALL reject benchmark loads lacking source, licence or as-of date, and SHALL flag rows older than the staleness limit `[DECISION NEEDED]`. | TC-GAP-D6-03 |
| F10-NR-06 | Benchmark data SHALL NOT be derived from any tenant's private data. | Lineage check (F21-NR-09) |
