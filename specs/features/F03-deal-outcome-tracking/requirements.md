# F03 Deal-Outcome Tracking — Requirements

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G1 not yet approved

## 1. Previous requirements

| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F03-PR-01 | Log each AI decision with the actual outcome | [claimed: docs/CUSTOMER_PRESENTATION.md Slide 4 #13] | Not implemented | [doc: docs/GAP_ANALYSIS.md §D9] |
| F03-PR-02 | Learn which screening signals predict returns per firm | Slide 4 #13 | Not implemented | §D9 |
| F03-PR-03 | A/B scoring, model performance dashboards | Slide 4 #13 | Not implemented | §D9 |
| F03-PR-04 | Fundability score history for startups | Slide 8 #9 | Not implemented | §B6 |
| F03-PR-05 | Outcomes feed back into scoring models across the platform | Slide 11 (before 2026-11-23) | **Withdrawn 2026-11-23** (owner): outcomes improve only the deciding tenant's own models | `steering/product.md` principle 6 |
| F03-PR-06 | Proposed `DealOutcome` model and signal-correlation endpoint | [doc: docs/SOLUTION_ARCHITECTURE.md §3.3] | Design proposal only | — |

## 2. New requirements

| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F03-NR-01 | WHEN the approval service records a final decision on a startup, THE SYSTEM SHALL publish `vc.approval.decided` carrying tenant, startup, decision, decision time and reviewer role. | Integration test with Kafka (testcontainers) |
| F03-NR-02 | WHEN eval consumes `vc.approval.decided`, THE SYSTEM SHALL create a `DealOutcome` {tenant_id, startup_id, outcome, outcome_at, scorecard_id, composite_score, dimension_scores, decided_by_role}. | Consumer test; record fields asserted |
| F03-NR-03 | `outcome` SHALL be one of `advanced`, `passed`, `ic_approved`, `ic_rejected`, `closed`, `dead`. | Schema validation test |
| F03-NR-04 | DealOutcome records SHALL be append-only; a correction SHALL be a new record referencing the corrected one. | Update/delete attempts fail; correction test |
| F03-NR-05 | THE SYSTEM SHALL NOT store reviewer names or founder PII in DealOutcome (role and ids only). | Schema review + test |
| F03-NR-06 | THE SYSTEM SHALL compute signal correlations, rubric recommendations and any learned statistic only from the requesting tenant's own outcomes. There is no cross-tenant or aggregate scheme (owner decision 2026-11-23, SYS-D-01 resolved), and a VC tenant's outcomes never reach a startup tenant's models. | Cross-tenant test: tenant A's correlation unaffected by tenant B's outcomes; startup tenant reads 0 VC outcomes |
| F03-NR-07 | IF fewer than the minimum sample (default 30 decided deals, configurable) exist for a dimension, THEN THE SYSTEM SHALL return "insufficient data" instead of a statistic. | Test at n = 29 and n = 30 |
| F03-NR-08 | WHEN reporting a correlation, THE SYSTEM SHALL include sample size, method and a 95% confidence interval. | Response schema test against a fixed synthetic dataset |
| F03-NR-09 | THE SYSTEM SHALL present correlations as recommendations; rubric weights SHALL change only by an authorised user action (partner/admin) and that change SHALL be audit-logged. | Test: no automatic weight change; audit entry on manual change |
| F03-NR-10 | THE SYSTEM SHALL return per-startup score history ordered by time, visible only within the owning tenant. | TC-GAP-D9-04 [doc: docs/testing/TEST_CASES.md §2.8]; cross-tenant test |
| F03-NR-11 | Existing eval RAG-quality endpoints SHALL keep working unchanged. | Existing eval suite (44 unit + 10 integration [doc: docs/GAP_ANALYSIS.md §F]) passes |

## 3. Open items
- Resolved 2026-11-23 (owner): SYS-D-01 cross-tenant learning — **per-tenant only**, no aggregate scheme.
- `[DECISION NEEDED]` Which approval decision types count as "final" for each outcome value (needs the approval `action_type` list [code: services/approval/app/schemas/review_item.py:15] mapped by the product owner).
- `[UNVERIFIED]` Whether screening persists `scorecard_id` per score so the snapshot can be referenced, rather than copied (F03-T01).
