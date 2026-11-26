# F06 Quota and Billing Hook — Skills and Evaluation

**Agents:** implementer; evaluator; tenancy-guard (counters, entitlements); evidence-auditor (G6).
**Knowledge:** Postgres row locking; webhook signature verification and idempotency; the chosen provider's hosted checkout; plan contents [doc: docs/CUSTOMER_PRESENTATION.md Slide 14].

| Suite | Pass |
|---|---|
| Concurrency (parallel requests at limit) | exact count honoured |
| Exhausted quota → 402, no model call | 100% |
| Bypass attempts (TC-SEC-10) | 0 successes |
| Webhook signature / replay | rejected / processed once |
| Plan-restricted task on Free (via F19) | denied |
| No card data (schema + log scan) | 0 findings |
