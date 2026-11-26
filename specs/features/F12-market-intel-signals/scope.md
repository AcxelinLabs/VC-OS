# F12 Market-Intel Signals (GitHub, Hacker News) — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P3

## Problem
Market intel runs generic Tavily web searches plus LLM synthesis; there is no GitHub, Hacker News or LinkedIn signal, and market size/saturation are heuristics based on competitor count [doc: docs/GAP_ANALYSIS.md §D7]. Customer materials claim all three signal types [claimed: docs/CUSTOMER_PRESENTATION.md Slide 4 #5].

## In scope
GitHub repository signals for mapped organisations; Hacker News discussion signals; source URLs and retrieval times on every signal; graceful degradation; labelling heuristics as heuristics; tenant confidentiality of outbound queries.

## Out of scope
LinkedIn (legal review first [doc: docs/SOLUTION_ARCHITECTURE.md §5 ADR-5]); paid market-sizing datasets (future decision).

## Acceptance gate (G5)
TC-GAP-D7-01…03 [doc: docs/testing/TEST_CASES.md §2.6].
