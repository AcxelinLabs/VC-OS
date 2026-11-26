# F08 Audit Trail Document Linkage and Notifications — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P1

## Problem
Decisions store a free-text comment and a `context_json` blob, with no link to the documents that informed them; notifications are a placeholder that only logs [doc: docs/GAP_ANALYSIS.md §D3, §D4]. The approval service publishes no events [code: grep of services/approval/app 2026-11-14], although an `ApprovalRequestedEvent` schema and topic exist [code: shared/events/schemas.py:52-59]. Slack/email integrations are planned [doc: docs/CUSTOMER_PRESENTATION.md Slide 12].

## In scope
Document/version linkage on decisions; append-only decision log; per-tenant LP-style export of decision history; approval events (`vc.approval.requested`, new `vc.approval.decided` shared with F03); email and Slack notifications per tenant with content-level controls.

## Out of scope
Other chat tools; mobile push; SMS.

## Acceptance gate (G5)
TC-GAP-D3-01/02 and TC-GAP-D4-01/02 [doc: docs/testing/TEST_CASES.md §2.3] pass; notification content tests.
