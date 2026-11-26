# F25 Batch / Cohort Screening — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

| Component | Design |
|---|---|
| Cohort | `cohort` (tenant_id, name, thesis_profile_id, status) + `cohort_item` (startup_id, job ids, status) with RLS |
| Jobs | Kafka-driven per-deck jobs reusing ingestion → screening; concurrency limit per tenant |
| Thesis profile | maps to a `ScorecardTemplate` weight set + filters [doc: docs/GAP_ANALYSIS.md §E — scorecard templates exist] |
| Estimate | tokens per deck × F19 catalog prices |
| Report | ranking + distributions; CSV/PDF export (F07 pipeline) |

**Threats:** cost blow-up (estimate + confirmation + budget), injected decks gaming rank (NR-07), inconsistent scoring (parity test, pinned model/template versions).

**Traceability:** NR-01 → T02 · NR-02 → T03 · NR-03 → T04 · NR-04 → T05 · NR-05 → T06 · NR-06, 07 → T05
