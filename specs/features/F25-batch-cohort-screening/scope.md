# F25 Batch / Cohort Screening and Thesis Fit — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P3 · **Origin:** competitor gap

## Problem / competitor gap
VC-side competitors claim thesis-weighted scoring with batch analysis and comparison reports (peachdeck — used to pre-screen a summit's application batch) [claimed: https://peachdeck.vc/], high-volume screening of 200+ decks/month (PitchAI) [claimed: https://pitchai.com/for/investors], and thesis-based ranking of inbound pitches (Venture Intake) [claimed: https://ventureintake.com/]. VC-OS scores one startup at a time, with configurable scorecard templates and a ranked pipeline view [doc: docs/GAP_ANALYSIS.md §E] — there is no batch intake, cohort comparison or fund-thesis profile.

## In scope
Bulk upload of a cohort (e.g. accelerator or demo-day applications); asynchronous scoring jobs with progress; fund thesis profile (stage, sector, geography, check size, must-haves/exclusions) feeding scorecard weights; cohort comparison report; export for jurors; cost estimate before run.

## Out of scope
Applicant-facing forms (could reuse F04 later); automatic rejections (humans decide).

## Acceptance gate (G5)
Batch of synthetic decks scored with identical results to one-by-one scoring; budget estimate within tolerance; thesis filters applied and explained.
