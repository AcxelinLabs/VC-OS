# F03 Deal-Outcome Tracking — Scope

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G0 not yet approved · **Phase:** P1

## Problem
Customer materials promise that every AI decision is logged with its real outcome and that VC-OS "learns which screening signals actually predict returns at your firm" [claimed: docs/CUSTOMER_PRESENTATION.md Slide 4 #13], and a fundability trajectory for founders (Slide 8 #9). The eval service that exists is a RAG-quality evaluator; it has no outcome model, signal correlation or A/B scoring [doc: docs/GAP_ANALYSIS.md §D9]. The approval service records decisions [doc: docs/GAP_ANALYSIS.md §D3] but publishes no event [code: grep of services/approval/app 2026-11-14 — no producer use], and no decision topic exists among the 7 Kafka topics [code: shared/events/topics.py].

## In scope
1. `DealOutcome` records written when a final decision is recorded (append-only, with correction records).
2. A `vc.approval.decided` event (new `BaseEvent` subclass) published by approval, consumed by eval.
3. Snapshot link to the screening result at decision time, using the existing scored-event fields (`composite_score`, `scorecard_id`, `dimension_scores`) [code: shared/events/schemas.py:34-40].
4. Per-tenant signal-correlation endpoint with minimum-sample rules and confidence intervals.
5. Per-startup score history (input to the F04 fundability dashboard).

## Out of scope
Cross-tenant learning — excluded permanently (owner decision 2026-11-23, SYS-D-01: per-tenant only; a VC tenant's outcomes never feed a startup tenant's models); automatic rubric re-weighting (recommendation only, human applies); fundability UI (F04); portfolio-return data ingestion beyond decision outcomes.

## Tenant boundary
Outcomes, correlations and score history are C2 data of the deciding tenant. Startup-sandbox score history is visible only to that sandbox tenant.

## Acceptance gate (G5)
F03-NR acceptance criteria pass, including the cross-tenant tests; correlation output refuses to report below the minimum sample.
