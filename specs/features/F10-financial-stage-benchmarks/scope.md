# F10 Financial Stage/Sector Benchmarks — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P3

## Problem
The anomaly detector uses fixed constants for every company — `RUNWAY_CRITICAL_MONTHS = 6`, `BURN_SPIKE_THRESHOLD = 0.25`, `REVENUE_CLIFF_THRESHOLD = 0.15`, `CAC_JUMP_THRESHOLD = 0.30`, `CHURN_SPIKE_THRESHOLD = 5.0` [code: services/financial/app/core/anomaly_detector.py:15-19] — while customer materials promise benchmarks "against real funded companies at your stage" [claimed: docs/CUSTOMER_PRESENTATION.md Slide 4 #6, Slide 8 #3]. Its 9 tests pass against those constants [test: services/financial/tests/unit/test_anomaly_detector.py → 9/9 passed, docs/testing/TEST_RESULTS.md §2.2].

## In scope
Benchmark dataset (stage × sector × metric percentile bands) stored as platform reference data (read-only to all tenants, F16 pattern); lookup with labelled fallback to the current constants; source, licence and as-of date shown with every comparison; data-quality checks; dataset versions registered (F21 MLOps).

## Out of scope
Building benchmarks from tenants' private data (blocked by SYS-D-01); choosing the data source (`[DECISION NEEDED]`).

## Acceptance gate (G5)
TC-GAP-D6-01…03 [doc: docs/testing/TEST_CASES.md §2.5]; existing 9 tests still pass for the fallback path.
