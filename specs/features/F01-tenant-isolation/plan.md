# F01 Tenant Isolation — Plan

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G3 not yet approved

| Step | Content | Tasks | Exit check |
|---|---|---|---|
| 1. Inventory | List every tenant table, store, cache and consumer per service | F01-T01 | Inventory reviewed by tenancy-guard; all `[UNVERIFIED]` items resolved |
| 2. Session + roles | Tenant-bound session, non-superuser roles, startup check | F01-T03, T04, T06 | Fail-closed tests green |
| 3. RLS rollout | Migration tooling for risk/approval/agent-runtime; RLS per service, one service per change | F01-T02, T05 | Layer-isolation test green per service |
| 4. Auth + events + cache | JWT hardening, consumer wrapper, cache key | F01-T07, T08, T09 | Unit + integration tests green |
| 5. Sandbox rules | Tenant class, exclusion filters, route guard | F01-T12 | TC-SEC-01/03/04/05/06 green |
| 6. Erasure + concurrency | Erasure path; concurrency test | F01-T10, T11 | TC-SEC-08, 09 green |
| 7. Verify + truth | Full TC-SEC suite in CI; update GAP_ANALYSIS §A11 status | F01-T13 | G5 then G6 |

**Order inside step 3:** start with a low-traffic service (portfolio — has alembic, 13/13 unit tests passing [test: services/portfolio/tests/unit → 13/13 passed, docs/testing/TEST_RESULTS.md §2.3]), then the rest.

**Rollback:** each RLS migration's downgrade disables the policy for that table only; role changes revert via `.env`. Rollback itself is logged as a security event.

**Dependency:** SYS-T01 (CI) should exist first so each RLS change is gated automatically.
