# F14 Warm-Intro Matcher → Investor-Fit Suggestions (public data only) — Scope

**Status:** v0.2 (2026-11-23), re-scoped by owner decision · supersedes Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P4

## Owner decision (2026-11-23)
Startup tenants and VC tenants never exchange data inside VC-OS, in any scenario (product principle 6, SYS-NR-18). v0.1 matched startups against opt-in profiles that VC tenants published, showed VC firms' "interest" signals, and routed intro requests with founder materials to firms inside VC-OS. All three move data between tenants, so all three are **withdrawn**.

## Problem
Customer materials promise that founders see "which VC firms are the best statistical fit and whether any VC firm on VC-OS has already signaled interest in your category" [claimed: docs/CUSTOMER_PRESENTATION.md Slide 8 #10; corrected 2026-11-23]. The "signaled interest" part is withdrawn. What remains is: help a founder decide which investors to approach, using only data that belongs to no tenant.

## In scope
- Investor-fit suggestions for a founder, computed in the founder's own startup tenant from:
  - the founder's own profile (stage, sector, geography, ask);
  - **platform reference data compiled from public sources** (investor name, published thesis, typical stage/sector/check size, public portfolio announcements), maintained by VC-OS like F16, with a source and date for every field.
- An explanation for each suggestion (which criteria matched, with sources).
- The founder contacts investors **themselves, outside VC-OS** (e.g. by e-mail). VC-OS shows public contact routes only where the investor publishes them.

## Out of scope
Any data of a VC tenant (profiles, pipelines, scores, memos, decisions, interest, users) for matching or display; intro requests, share packages or messages routed through VC-OS; telling a VC tenant that a founder looked at it; payments for intros.

## Acceptance gate (G5)
Data-boundary tests (0 reads of any VC-tenant table or store); every suggested field traces to a public source; explanation coverage; fairness review recorded.

`[CONFIRM]` with the owner: platform reference data about investors, compiled from public sources and owned by no tenant, is allowed under principle 6 (as for F16 comparables). If not, F14 is withdrawn entirely.
