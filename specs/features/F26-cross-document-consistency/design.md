# F26 Cross-Document Consistency — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

| Component | Design |
|---|---|
| Claim extractor | LLM extraction (F19 task `extraction`) into a schema {metric, value, unit, period, doc_id, locator, quote}; financial models reuse the financial KPI extractor where possible [doc: docs/GAP_ANALYSIS.md §D6] |
| Normaliser | deterministic unit/period conversion |
| Comparator | group by metric + period; tolerance per metric `[DECISION NEEDED]` |
| Output | `consistency_flag` (tenant_id, startup_id, metric, claim_a, claim_b, delta) with RLS → shown in risk view and offered to memo drafting with both citations |
| Versioning | compare claim sets between document versions |

**Threats:** hallucinated claims (quote span required and verified to exist in source text), injection in documents (F02), false accusations (neutral wording, human review).

**Traceability:** NR-01 → T02 · NR-02 → T03 · NR-03, 04 → T04 · NR-05 → T05 · NR-06, 07 → T02, T04
