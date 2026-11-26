# F03 Deal-Outcome Tracking — Plan

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G3 not yet approved

| Step | Content | Tasks | Exit check |
|---|---|---|---|
| 0. Decisions | Outcome mapping; final-decision types; SYS-D-01 stays "per-tenant only" unless decided | human | decisions recorded in `specs/system/requirements.md` §3 |
| 1. Verify | Where screening scores and scorecard ids persist | F03-T01 | evidence recorded |
| 2. Event | `ApprovalDecidedEvent`, topic, approval producer | F03-T02, T03 | Kafka integration test |
| 3. Store | `deal_outcome` table (RLS), consumer | F03-T04, T05 | consumer + append-only tests |
| 4. Analytics | correlation + score history endpoints | F03-T06, T07 | statistics tests on fixed synthetic data; cross-tenant tests |
| 5. Verify + truth | eval regression; update GAP_ANALYSIS §D9 | F03-T08, T09 | G5, G6 |

**Dependencies:** F01 (RLS + consumer wrapper) before step 3; approval decision flow from F08 should be stable before step 2.
**Rollback:** consumer can be paused; table is additive; no existing endpoint changes.
