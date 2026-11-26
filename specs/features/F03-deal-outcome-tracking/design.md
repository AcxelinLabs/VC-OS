# F03 Deal-Outcome Tracking — Design

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G2 not yet approved

## 1. Flow
```
approval: final decision saved
  └─ publish vc.approval.decided  (ApprovalDecidedEvent(BaseEvent) — tenant_id from session)
eval consumer (tenant-bound session, F01 wrapper)
  ├─ look up latest screening result for startup (scorecard_id, composite, dimensions)  [UNVERIFIED source, F03-T01]
  └─ insert DealOutcome (append-only)
eval API
  ├─ GET /v1/eval/outcomes?startup_id=…           (tenant-scoped)
  ├─ GET /v1/eval/signal-correlation               (tenant-scoped; min-sample rule)
  └─ GET /v1/eval/score-history/{startup_id}       (tenant-scoped)
```

## 2. Data model (eval service, inherits `TenantAwareBase` [code: shared/models/base.py:14])
| Table | Columns | Notes |
|---|---|---|
| `deal_outcome` | id, tenant_id, startup_id, outcome (enum), outcome_at, scorecard_id, composite_score, dimension_scores (JSON), decided_by_role, source_event_id, corrects_id (nullable) | RLS (F01-R-02); no UPDATE/DELETE grants for service role |
| `score_history` view | startup_id, scored_at, composite_score, dimension_scores | built from screening events or screening API `[UNVERIFIED]` |

## 3. Correlation method
- Binary target: favourable (`advanced`, `ic_approved`, `closed`) vs. unfavourable (`passed`, `ic_rejected`, `dead`) — mapping is `[DECISION NEEDED]` with the product owner.
- Per dimension: point-biserial correlation with 95% CI (Fisher z); optional logistic regression across dimensions when n ≥ 10 × number of dimensions.
- Below the minimum sample → `insufficient_data`. Results labelled "association, not causation".

## 4. Threat model
| Threat | Mitigation | Requirement |
|---|---|---|
| Cross-tenant learning leak | Per-tenant computation only; no aggregation path exists (SYS-D-01 resolved 2026-11-23) | NR-06 |
| Re-identification of reviewers | Role only, no names | NR-05 |
| Silent history rewrite | Append-only + corrections | NR-04 |
| Spurious "insights" from tiny samples | Minimum sample + CI | NR-07, NR-08 |
| Automated rubric drift | Human-applied weights + audit | NR-09 |
| Forged decision events | Tenant from producer session; consumer validates envelope (F01-NR-08) | NR-01 |

## 5. Traceability
| Requirement | Element | Task |
|---|---|---|
| NR-01 | event + approval producer | F03-T02, T03 |
| NR-02–05 | consumer + table | F03-T04, T05 |
| NR-06–09 | correlation endpoint | F03-T06 |
| NR-10 | score history | F03-T07 |
| NR-11 | regression run | F03-T08 |
