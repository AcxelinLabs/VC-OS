# System Scope — VC-OS Multi-Tenant SaaS

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G0 not yet approved · **Approver:** Product owner (TBD)

## 1. Mission of this spec program
Bring VC-OS from "13 working services with unverified marketing claims" [doc: docs/GAP_ANALYSIS.md, headline] to a multi-tenant SaaS platform whose every claim is backed by code and tests, with zero cross-tenant data exposure and guarded AI behaviour.

## 2. In scope
| Area | Notes |
|---|---|
| All 13 backend services, `shared/`, VC-firm `frontend/` | As built [doc: docs/SOLUTION_ARCHITECTURE.md §2.3] |
| Platform-wide tenancy (F01), AI guardrails (F02), deal-outcome tracking (F03) | P0 features — full specs exist |
| Gap-closure features F04–F13 | Registered; specs to be generated [doc: docs/GAP_ANALYSIS.md §B, §D] |
| Roadmap features F14–F16 | Registered |
| Local Docker deployment verification (F17) | Built 2026-07-15, never run end to end |
| Development harness: specs, agents, skill, gates, CI | `specs/`, `.claude/agents/`, `.claude/skills/vcos-sdd/` |

## 3. Out of scope (until explicitly brought in)
| Item | Reason |
|---|---|
| AWS migration (F18) | Phase 2; must follow F01/F02 so tenancy is designed once [doc: docs/SOLUTION_ARCHITECTURE.md §4] |
| Silo tenancy (dedicated DB per enterprise tenant) | Phase 2 [doc: docs/AWS_DEPLOYMENT.md §5] |
| Processing PHI | No HIPAA program (`steering/guardrails.md` §4) |
| Pricing, billing provider choice, marketing copy | Business decisions; F06 covers only quota enforcement mechanics |
| LinkedIn scraping for founder checks | Legal review first [doc: docs/SOLUTION_ARCHITECTURE.md §5 ADR-5] |

## 4. Tenant boundary definition
- **Tenant** = one VC firm (`tenant_id` from token) or, once built, one startup sandbox (`startup-sandbox:<id>`).
- **Inside the boundary:** every artifact created from that tenant's inputs or users — rows, files, chunks, vectors, graph nodes/edges, cache entries, events, logs, traces, eval records, outcome records, derived statistics.
- **Crossing the boundary** is allowed only for: (a) platform-operator administration with audit logging, (b) explicitly consented sharing that a future spec defines `[DECISION NEEDED]`. Nothing else.

## 5. Data classes
| Class | Examples | Handling |
|---|---|---|
| C1 Platform | code, configs, synthetic test data | normal |
| C2 Tenant-confidential | decks, memos, scores, pipeline, financials | tenant-isolated, encrypted in transit; never in other tenants' context |
| C3 Personal (PII) | founder names, emails, phones, bios | C2 + minimisation, redaction before LLM when not needed, never logged |
| C4 Prohibited for processing | PHI; government IDs; bank/card numbers | detect → quarantine → notify; never sent to an LLM |

## 6. Acceptance (system-level exit for Phase 1)
1. SYS-NR-01…SYS-NR-12 in `requirements.md` met with test evidence.
2. Cross-tenant adversarial suite (TC-SEC-01…10 [doc: docs/testing/TEST_CASES.md §3]) passing in CI.
3. Every row in `docs/VC-OS_Feature_Status_and_Competitor_Comparison.md` §3.2 either fixed or re-labelled truthfully.
