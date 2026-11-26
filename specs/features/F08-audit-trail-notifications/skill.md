# F08 Audit Trail and Notifications — Skills and Evaluation

**Agents:** implementer; evaluator; tenancy-guard; evidence-auditor (G6 — Slide 4 #10 status).
**Knowledge:** approval models [doc: docs/GAP_ANALYSIS.md §D3]; Kafka producer [code: shared/events/producer.py]; SMTP; Slack incoming webhooks.

| Suite | Pass |
|---|---|
| TC-GAP-D3-01/02 | pass |
| TC-GAP-D4-01/02 (SMTP/Slack sandbox, never real sends in CI) | pass |
| Content level (default minimal) | pass |
| Webhook isolation across tenants | 0 misroutes |
| Append-only | update/delete rejected |
