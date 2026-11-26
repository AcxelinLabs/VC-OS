# F23 Investor Outreach Assistant (founder side) — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P4 · **Origin:** competitor gap

## Problem / competitor gap
Evalyze claims investor matching across 20,000+ investors and AI-drafted outreach emails that founders approve and send from their own inbox [claimed: https://www.evalyze.ai/] [doc: docs/VC-OS_Feature_Status_and_Competitor_Comparison.md §4.2]. VC-OS has no investor directory and no outreach drafting. F14 was re-scoped on 2026-11-23 to investor-fit suggestions from public reference data only. Outreach drafted here must never use any VC tenant's data, and the founder sends it from their own inbox (product principle 6).

## In scope
Personalised outreach **drafts** for investors the founder selects — from F14 opt-in firm profiles and F16 licensed public investor data; founder edits and sends from their own email client; outreach tracker (who, when, status) — this also covers Slide 12's "Investor CRM lite for founders".

## Out of scope
VC-OS sending email on the founder's behalf (would need explicit approval design and anti-spam compliance — `[DECISION NEEDED]` for any later version); scraping investor contact data; buying contact lists.

## Acceptance gate (G5)
Drafts grounded only in the founder's own materials and the investor's published profile; no sending path exists; tracker isolated per sandbox.
