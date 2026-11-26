# VC-OS — Test Plan

**Date:** 2026-07-13
**Companion documents:** [GAP_ANALYSIS.md](../GAP_ANALYSIS.md), [SOLUTION_ARCHITECTURE.md](../SOLUTION_ARCHITECTURE.md), [TEST_ARCHITECTURE.md](TEST_ARCHITECTURE.md), [TEST_CASES.md](TEST_CASES.md), [TEST_RESULTS.md](TEST_RESULTS.md)

## 1. Objectives

1. Confirm the existing ~470 tests continue to pass as a regression baseline (Track 0).
2. Verify each Phase 1 gap-closure item from `SOLUTION_ARCHITECTURE.md` §3 before it is marketed as done again (Track 1).
3. Close the highest-risk untested surface — cross-tenant data isolation — before the startup self-service tier ships (Track 2, highest priority).
4. Stand up the two missing test layers (E2E, load) so Phase 1 and Phase 2 work has real regression protection (Track 3).

## 2. Scope

**In scope:** all 13 services, `shared/`, `frontend/`, and the new `frontend-startup/` app once it exists; the Phase 1 items listed in `SOLUTION_ARCHITECTURE.md` §3.2 and §3.4.

**Out of scope for this plan:** Phase 2 AWS migration testing (no code exists yet — a separate test plan should be written when Phase 2 starts, informed by this one's structure). Load/cost testing of Bedrock/Lambda is explicitly deferred.

## 3. Entry / exit criteria

| Gate | Entry criteria | Exit criteria |
|---|---|---|
| Track 0 — regression baseline | Local dev stack (`make infra-up`) running, deps installed per service | `make test-unit` and `make test-integration` both green; results captured in [TEST_RESULTS.md](TEST_RESULTS.md) |
| Track 1 — gap-closure verification | Corresponding Phase 1 code change merged | New tests (per `TEST_CASES.md`) pass; no regression in Track 0 suite |
| Track 2 — tenant isolation | Startup-sandbox tenant model implemented (`SOLUTION_ARCHITECTURE.md` §3.4) | Zero cross-tenant leakage across RAG, entity graph, screening, memo, financial, portfolio, approval — proven by adversarial test cases (TC-SEC-*), not just absence of errors |
| Track 3 — E2E/load foundation | Playwright/k6 added to at least one real scenario each | CI (once it exists) runs the smoke E2E path on every merge to main; load baseline numbers recorded |

## 4. Test tracks and schedule (illustrative — align to actual sprint cadence)

| Track | Content | Depends on |
|---|---|---|
| **Track 0 — Regression baseline** | Execute all existing unit + integration suites, unmodified. Establish current pass/fail baseline (see [TEST_RESULTS.md](TEST_RESULTS.md) — could not be executed live in this environment; documented as a to-do with exact repro commands). | Environment provisioning only |
| **Track 1a — Connectors & parsing** | Gmail/Drive connector tests, image/OCR parser tests (Gap D1) | `SOLUTION_ARCHITECTURE.md` §3.2 row D1 shipped |
| **Track 1b — Memo workflow** | Approval endpoint state machine, Kafka event emission (Gap D2) | §3.2 row D2 |
| **Track 1c — Approval trail & notifications** | Document-linkage schema, real notification dispatch against sandbox SMTP/Slack (Gap D3, D4) | §3.2 rows D3, D4 |
| **Track 1d — Agent-runtime checkpoints** | Pause/resume workflow state machine (Gap D5) | §3.2 row D5 |
| **Track 1e — Financial benchmarks** | Stage/sector benchmark lookup correctness + data coverage (Gap D6) | §3.2 row D6 |
| **Track 1f — Market-intel signals** | GitHub/HN enrichment correctness, graceful degradation when API unavailable (Gap D7) | §3.2 row D7 |
| **Track 1g — Risk continuous scanning** | Scheduler-triggered re-scan, dedup of re-fired alerts (Gap D8) | §3.2 row D8 |
| **Track 1h — Eval outcome tracking** | `DealOutcome` CRUD, signal-correlation math, this track ALSO feeds Track 2 (new sensitive data) | §3.3 |
| **Track 2 — Tenant isolation (highest priority)** | Adversarial cross-tenant tests across every service that reads `tenant_id`; second-identity-boundary AuthZ tests; RAG exclusion filter | §3.4 (startup sandbox model) shipped in at least one service to start (RAG recommended first) |
| **Track 3a — E2E foundation** | Playwright smoke test: VC-firm login → upload deck → screening score → memo draft → approve. Second smoke test: startup login → upload deck → get scorecard/feedback | `frontend-startup/` exists for the second scenario; first scenario can start immediately against current frontend |
| **Track 3b — Load foundation** | k6 scripts: ingestion large-PDF throughput, RAG concurrent retrieval latency, screening batch-scoring throughput | Track 0 baseline green |
| **Track 3c — CI pipeline** | Wire Track 0 + Track 1 + Track 3a-smoke into a CI workflow gating merges | Recommend doing this in parallel with Track 0, not after — flagged as a repo gap in `TEST_ARCHITECTURE.md` §2.4 |

## 5. Risk-based prioritization

| Priority | Area | Why |
|---|---|---|
| P0 | Cross-tenant isolation (Track 2) | A leak between a startup's sandboxed deck and a VC firm's private RAG/screening pipeline is a trust-ending, possibly legally-exposing bug. No RLS exists today (Gap A11) — isolation is 100% application-layer discipline, which is exactly the kind of thing that regresses silently. |
| P0 | Regression baseline (Track 0) | ~470 tests currently have no confirmed CI enforcement (no CI config found in repo). Establishing and then protecting this baseline is prerequisite to everything else. |
| P1 | Approval notifications & audit trail (Track 1c) | These are compliance/governance-facing claims (LP audit trail) already told to customers; currently a logging placeholder. |
| P1 | Memo approval workflow (Track 1b) | Directly contradicts a specific "✅ Implemented" claim; likely to surface as a support ticket first. |
| P2 | Agent-runtime checkpoints, financial benchmarks, market-intel signals, risk scanning (Tracks 1a, 1d–1g) | Real gaps but lower blast radius than P0/P1 items — feature quality, not trust or security. |
| P2 | E2E + load foundation (Track 3) | Needed for long-term health but not blocking near-term gap-closure ships. |

## 6. Roles & responsibilities (template — fill in with actual team)

| Role | Responsibility |
|---|---|
| Service owner (per microservice) | Owns unit + service-integration tests for their service; signs off Track 1 items touching their service |
| Platform/QA lead | Owns Track 2 (tenant isolation) and Track 3c (CI) — cross-cutting, must not be owned by a single service team |
| Frontend owner | Owns Track 3a Playwright scenarios for both `frontend/` and `frontend-startup/` |

## 7. Deliverables

1. Updated per-service test suites for every Phase 1 change (Tracks 1a–1h).
2. New `tests/security/` suite (Track 2) — see [TEST_CASES.md](TEST_CASES.md) TC-SEC-* series.
3. New `tests/e2e/` suite (currently empty) populated with at least the two smoke scenarios in Track 3a.
4. New `tests/load/` directory with k6 scripts (Track 3b).
5. CI workflow definition (Track 3c) — not authored as part of this documentation pass; flagged as the top infrastructure follow-up.
6. [TEST_RESULTS.md](TEST_RESULTS.md) — baseline results document, to be re-run and updated once a working local/CI environment executes the suite (this audit's environment had neither Docker running nor Python dependencies installed — see that document for exact reproduction steps).

## 8. Assumptions & constraints

- This plan assumes Phase 1 code changes land incrementally per `SOLUTION_ARCHITECTURE.md` §3.2/§3.4, not as one big-bang release — tracks are ordered so each is independently testable.
- No production or customer data will be used in any test tier; synthetic data via `faker`/`factory-boy` and a seeded multi-tenant fixture set (see `TEST_ARCHITECTURE.md` §2.3).
- LinkedIn-based founder background checks (mentioned in `docs/CUSTOMER_PRESENTATION.md` Slide 12) are explicitly **not** planned or tested per `SOLUTION_ARCHITECTURE.md` ADR-5 pending legal review.
