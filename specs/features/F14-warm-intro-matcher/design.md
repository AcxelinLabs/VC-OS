# F14 Investor-Fit Suggestions — Design

**Status:** v0.2 (2026-11-23) · re-scoped (no data exchange between tenants) · **Gate:** G2 not yet approved

| Component | Design |
|---|---|
| Investor reference data | `investor_reference` in the platform reference area (F16 pattern), owned by no tenant, compiled from public sources by a platform job; every field has `source_url` and `retrieved_at`; no VC tenant writes to it. v0.1's `public_firm_profile` written by VC tenants is **withdrawn**. |
| Startup profile | from the founder's own startup tenant (stage, sector, geography, ask) |
| Matcher | transparent scoring over reference criteria, run in the startup tenant's session (rule-based first; any learned model registered in F21 with a model card) |
| Contact | public contact routes only, as published by the investor; the founder e-mails outside VC-OS. v0.1's intro flow is **withdrawn**. |
| Data boundary | no query to any VC tenant's tables or stores (RLS + code review + boundary test); no events to VC tenants |

**Threats:** reading VC-tenant data (NR-02), notifying or contacting a VC tenant (NR-03), stale or unsourced reference data (NR-01), discriminatory matching (NR-06).

**Traceability:** NR-01 → T02 · NR-02, NR-03 → T03 · NR-04 → T04 · NR-06 → T06 · NR-07 → T07
