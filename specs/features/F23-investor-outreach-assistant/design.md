# F23 Investor Outreach Assistant — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

| Component | Design |
|---|---|
| Agent | `outreach-drafter` (F20, startup persona); tools: read own deck summary/memo, read investor profile (F14/F16); no email tool |
| Prompt | F21 registry; grounding check (F02-NR-05) against founder materials |
| Tracker | `outreach_entry` (tenant_id, investor_ref, status, dates, notes) with RLS |
| UI | investor list → draft → copy/export; tracker board |

**Threats:** fabricated traction claims (NR-03), spam/abuse (no send path; quota), use of non-consented contact data (NR-05).

**Traceability:** NR-01, 03 → T02 · NR-02 → T03 · NR-04 → T04 · NR-05 → T02 · NR-06 → T05
