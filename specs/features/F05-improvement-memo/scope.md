# F05 Improvement-Memo Mode — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P2

## Problem
The memo service drafts investment memos for VC firms; there is no founder-facing "improvement memo" (grep for "improvement" in `services/memo` returns nothing) [doc: docs/GAP_ANALYSIS.md §B4]. Memo creation already takes a `template_type` [code: frontend/src/lib/api.ts:38-39].

## In scope
New template `improvement` with sections Strengths, Weaknesses, Specific Slide Suggestions, Comparable Funded Companies, Recommended Next Steps [doc: docs/AWS_DEPLOYMENT.md §7]; grounding in the founder's own deck; comparables only from platform reference data (F16); startup persona routing (F19); quota counting (F06); export (shared with F07).

## Out of scope
Rewriting slides automatically; sending the memo to VCs (SYS-D-02).

## Acceptance gate (G5)
Grounding suite (every suggestion cites the founder's own slide/page); no invented comparables; persona/tenant tests.
