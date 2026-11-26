# F03 Deal-Outcome Tracking — Tasks

**Status:** Draft v0.1 (2026-11-14) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F03-T01 | Verify where screening scores and `scorecard_id` persist and how to read them per startup | NR-02, NR-10 | evidence table in `design.md` | evidence-auditor | — |
| F03-T02 | Add `ApprovalDecidedEvent(BaseEvent)` and `vc.approval.decided` topic (+ kafka-init) | NR-01 | schema unit test | implementer | — |
| F03-T03 | Publish the event from approval on final decision | NR-01 | Kafka integration test | implementer | T02, F08 decision flow, human mapping decision |
| F03-T04 | `deal_outcome` model + migration with RLS; append-only grants | NR-02–05 | migration + append-only tests | implementer | F01-T05 |
| F03-T05 | Eval consumer using F01 tenancy wrapper | NR-02 | consumer test | implementer | T02, T04, F01-T08 |
| F03-T06 | Signal-correlation endpoint (min sample, CI, recommendations only) | NR-06–09 | statistics + cross-tenant tests | implementer | T05 |
| F03-T07 | Score-history endpoint | NR-10 | TC-GAP-D9-04 + cross-tenant test | implementer | T01, T04 |
| F03-T08 | Run eval regression suite | NR-11 | existing eval tests pass (raw counts) | evaluator | T05–T07 |
| F03-T09 | Update GAP_ANALYSIS §D9 and Slide 4 #13 status with evidence | SYS-NR-11 | G6 record | evidence-auditor | T08 |
