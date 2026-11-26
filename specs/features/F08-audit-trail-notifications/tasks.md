# F08 Audit Trail and Notifications — Tasks

**Status:** Draft v0.1 (2026-11-15) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F08-T01 | Verify Decision/ReviewItem fields and `notification_service.py` | PR-01, PR-02 | evidence note | evidence-auditor | — |
| F08-T02 | `evidence_refs` + append-only grants (migration, RLS) | NR-01, NR-02 | TC-GAP-D3-01 | implementer | F01-T02, F01-T05 |
| F08-T03 | Decision-history export | NR-03 | TC-GAP-D3-02 | implementer | T02 |
| F08-T04 | Approval producer + `ApprovalDecidedEvent` | NR-04 | Kafka tests | implementer | F03-T02 |
| F08-T05 | Notifier consumer, SMTP + Slack adapters, retry, dead-letter | NR-05, NR-06 | TC-GAP-D4-01/02 | implementer | T04, F01-T08 |
| F08-T06 | Per-tenant channel secrets + preferences + content level | NR-07, NR-08 | content + isolation tests | implementer | T05 |
