# F09 Agent Human Checkpoints — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P1

## Problem
Workflows run to completion or failure with no pause for human review [doc: docs/GAP_ANALYSIS.md §D5], although the event schema already describes "a workflow checkpoint requires human approval" [code: shared/events/schemas.py:52-54]. F02 (guard flags), F19 (`REQUIRE_APPROVAL`) and F07 (memo publication) all need a pause/resume mechanism.

## In scope
Checkpoint policy per workflow type; pause state; approval through the approval service; resume without re-running completed steps; reject and timeout handling; audit. Implemented with LangGraph interrupts (F20) if F20 is approved; otherwise as a `pending_approval` state in the bespoke engine `[DECISION NEEDED]`.

## Out of scope
New approval UI beyond the existing approvals page.

## Acceptance gate (G5)
TC-GAP-D5-01…04 [doc: docs/testing/TEST_CASES.md §2.4] pass.
