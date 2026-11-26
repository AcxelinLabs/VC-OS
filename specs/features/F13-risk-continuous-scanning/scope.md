# F13 Continuous Risk Scanning — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P3

## Problem
Risk analysis is one-shot and API-triggered; there is no scheduler, and adverse-event detection runs only when a search client is injected [doc: docs/GAP_ANALYSIS.md §D8]. Customer materials say VC-OS "continuously scans" founders, cap tables and contracts [claimed: docs/CUSTOMER_PRESENTATION.md Slide 4 #8].

## In scope
Per-tenant scheduled re-scans for portfolio and pipeline companies; finding deduplication; alerts on new findings via the existing `vc.portfolio.alert` topic [doc: docs/GAP_ANALYSIS.md §A6]; public adverse-media search for founders; cost budgets; human dismissal with reason.

## Out of scope
LinkedIn or people-search data brokers (ADR-5); background checks requiring the subject's consent under FCRA-style rules (`[DECISION NEEDED — legal]`).

## Acceptance gate (G5)
TC-GAP-D8-01…03 [doc: docs/testing/TEST_CASES.md §2.7].
