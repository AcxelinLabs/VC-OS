# F26 Cross-Document Consistency (Contradiction Detection) — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P3 · **Origin:** competitor gap

## Problem / competitor gap
Venture Diligence claims structured deck analysis with source references and contradiction detection [claimed: https://venture-diligence.com/en/]. VC-OS extracts KPIs from financial models [doc: docs/GAP_ANALYSIS.md §D6] and builds citations for memos [§D2], but nothing compares claims across a startup's documents (deck vs. financial model vs. data-room files vs. prior versions).

## In scope
Claim extraction with citations per document (metrics such as ARR, revenue, burn, runway, customers, headcount, raise amount, dates); normalisation (units, periods); cross-document comparison; flags with both sources; version-to-version change tracking for the same startup; output to risk findings and memo drafting.

## Out of scope
Judging which document is correct; external fact-checking against third-party data (future, via F12/F16).

## Acceptance gate (G5)
Golden set of synthetic document pairs with planted contradictions: recall and precision measured and recorded; every flag cites both sources.
