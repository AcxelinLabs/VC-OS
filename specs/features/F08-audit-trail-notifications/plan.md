# F08 Audit Trail and Notifications — Plan

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G3 not yet approved

| Step | Content | Tasks | Exit |
|---|---|---|---|
| 1 | Verify Decision/ReviewItem models and notification service | T01 | evidence |
| 2 | Linkage + append-only + export | T02, T03 | TC-GAP-D3-* |
| 3 | Approval events | T04 | Kafka tests |
| 4 | Notifier + channels + preferences | T05, T06 | TC-GAP-D4-* |

**Dependencies:** F01 (RLS, consumer wrapper). F03 and F07 consume the decided event.
