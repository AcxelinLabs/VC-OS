# F06 Quota and Billing Hook — Plan

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G3 not yet approved

| Step | Content | Tasks | Exit |
|---|---|---|---|
| 0 | Billing provider, period definition, what counts as a "review" | human | recorded |
| 1 | Verify "metered endpoints" claim | T01 | evidence |
| 2 | Entitlements + counters + enforcement | T02, T03 | concurrency tests |
| 3 | F19 plan hook | T04 | routing tests |
| 4 | Billing webhook + audit | T05, T06 | signature/idempotency tests |
| 5 | Plan page in startup app | T07 | E2E |

**Dependencies:** F04 (tenants), F19 (plan-aware routing).
**Rollback:** enforcement flag; with billing disabled every startup tenant stays on Free limits (fail safe, not open).
