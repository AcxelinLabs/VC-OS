# F16 Comparables Data Seed (Platform Reference Data) — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P4

## Problem
"Show me 5 companies that raised a seed round with a similar pitch" needs a funded-company dataset; Slide 12 lists an ETL from Crunchbase/PitchBook/public filings (1–2 weeks, HIGH) and a public-deck corpus (1 week, MEDIUM) as not built [doc: docs/CUSTOMER_PRESENTATION.md Slide 8 #8, Slide 12]. Today all data in VC-OS belongs to a tenant; there is no place for platform-wide reference data.

## In scope
A platform reference-data area readable by all tenants and writable only by an operator pipeline; funded-company records with provenance and licence; optional public-deck corpus where licences allow; refresh, correction and takedown processes; entity canonicalisation reuse.

## Out of scope
Using any tenant's data to build reference data; choosing the data vendor (`[DECISION NEEDED]` — vendor terms may forbid this use `[UNVERIFIED]`).

## Acceptance gate (G5)
Read-only enforcement for tenant roles; provenance completeness; no tenant-derived rows.
