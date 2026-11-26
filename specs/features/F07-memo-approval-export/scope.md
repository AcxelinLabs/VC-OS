# F07 Memo Approval Workflow and Export — Scope

**Status:** v0.2 (2026-11-22) · **Phase:** P1

## Problem
Memo generation is marketed with an "approval workflow" [doc: docs/CUSTOMER_PRESENTATION.md Slide 4 #7], but the memo service has no approve/reject/status endpoints and export accepts JSON only [doc: docs/GAP_ANALYSIS.md §D2]. A separate approval queue already exists and the frontend calls its approve/reject endpoints [code: frontend/src/lib/api.ts:70-82]; its review-item action types include `publish_memo` [code: services/approval/app/schemas/review_item.py:15].

## In scope
Memo status lifecycle; submission creates an approval review item (reuse the approval service — no second approval system); partner/admin decisions; immutability of approved versions; Markdown and PDF export with citations.

## Out of scope
Audit-trail document linkage and notifications (F08); workflow pauses (F09); DOCX export (`[DECISION NEEDED]`).

## Acceptance gate (G5)
TC-GAP-D2-01…05 [doc: docs/testing/TEST_CASES.md §2.2] pass. Note 2026-11-22: TC-GAP-D2-01…04 named memo-service `approve`/`reject` endpoints; per F07-R-01 decisions are made in the approval service, so the cases were corrected to the submit endpoint and the approval queue (see TEST_CASES.md).
