# VC-OS — Test Architecture

**Date:** 2026-07-13
**Companion documents:** [GAP_ANALYSIS.md](../GAP_ANALYSIS.md), [SOLUTION_ARCHITECTURE.md](../SOLUTION_ARCHITECTURE.md), [TEST_PLAN.md](TEST_PLAN.md), [TEST_CASES.md](TEST_CASES.md), [TEST_RESULTS.md](TEST_RESULTS.md)

## 1. Purpose

Define the test strategy for VC-OS's existing 13-service architecture, extended to cover the Phase 1 gap-closure work in `SOLUTION_ARCHITECTURE.md`. This document describes **how** the system is tested (layers, tooling, environments, data strategy); [TEST_PLAN.md](TEST_PLAN.md) describes **what** gets tested and when; [TEST_CASES.md](TEST_CASES.md) is the executable-level detail.

## 2. Existing test architecture (as verified in the codebase)

### 2.1 Test pyramid — current shape

```
                    ┌─────────────┐
                    │   E2E (0)   │  ← tests/e2e/ — EMPTY, placeholder only
                    ├─────────────┤
                    │ Integration │  ← 96 tests, top-level tests/integration/
                    │   (~150)    │     + per-service tests/integration/ (~50 more)
                    ├─────────────┤
                    │    Unit     │  ← ~370 tests, per-service tests/unit/
                    │   (~370)    │
                    └─────────────┘
```

This is inverted from a healthy pyramid at the top (zero E2E) but otherwise reasonable — unit tests dominate, integration tests are substantial and real (not skeletons), confirmed by direct code audit. See [GAP_ANALYSIS.md](../GAP_ANALYSIS.md) §F for exact per-service counts.

### 2.2 Layers and tooling

| Layer | Scope | Tooling | Location | Runs against |
|---|---|---|---|---|
| **Unit** | Single function/class within one service (parsers, scorers, canonicalizers, rule engines) | `pytest`, `pytest-asyncio`, `pytest-mock`, `faker`, `factory-boy` | `services/{name}/tests/unit/` | Mocked dependencies (LLM client, DB session, HTTP clients) — no containers |
| **Service integration** | One service's API + its own DB, exercised through FastAPI's test client | `pytest`, `httpx`, `testcontainers[postgres]` | `services/{name}/tests/integration/` | Real ephemeral Postgres container per test session; Kafka/Qdrant/Neo4j mocked or stubbed |
| **Cross-service integration** | Multiple services collaborating (e.g. ingestion → entity → rag pipeline, agent-runtime calling siblings) | `pytest`, `httpx`, `testcontainers[postgres,kafka]` | `tests/integration/test_phase{1,2,3}_integration.py` | Real Postgres + Kafka containers; individual services run in-process or via test client, not full Docker Compose |
| **End-to-end** | Full user journey through the running stack (browser or API-level, full docker-compose up) | `playwright` (browser), scripted API flows | `tests/e2e/` — **currently empty** | Full `docker-compose.yml` stack |
| **Load/performance** | Throughput and latency under load | `k6` (listed in `requirements-dev.txt`, no scripts found) | *(to be created)* `tests/load/` | Full stack, staging-like environment |
| **Contract** | Request/response schema stability between services (e.g. agent-runtime ↔ screening ↔ memo) | *(not present today)* — recommended: `pytest` + JSON-schema snapshot, or `schemathesis` against each service's OpenAPI spec | *(to be created)* `tests/contract/` | Per-service OpenAPI schema, no live dependencies needed |
| **Security** | AuthZ boundary enforcement, tenant-isolation bypass attempts, injection | Partially covered inside `services/iam/tests/` (`test_rbac.py`, `test_abac.py`) and ad hoc; no dedicated cross-service suite | `services/iam/tests/` + *(to be created)* `tests/security/` | Real Postgres, Keycloak (or mocked JWKS) |

### 2.3 Test data strategy

- **Unit**: `faker` + `factory-boy` generate synthetic entities (startups, documents, decisions). No shared fixtures across services beyond `conftest.py` per service.
- **Integration**: `testcontainers` spins up ephemeral Postgres (and Kafka where needed) per test session; each test truncates/rolls back between cases via transaction-scoped fixtures. No production or anonymized-production data is used anywhere — appropriate for a system that will hold real deal-flow/PII data.
- **E2E (to be built)**: needs a seed script producing a deterministic multi-tenant dataset (≥2 tenants, ≥1 startup-sandbox tenant once Phase 1 ships) so cross-tenant leakage tests are meaningful.

### 2.4 Environments

| Environment | Purpose | How it's started |
|---|---|---|
| Local dev | Unit + service-integration tests during development | `make infra-up` (Postgres/Redis/Kafka/Qdrant/Neo4j/Keycloak/Temporal) then `make test-unit` / `make test-integration` |
| CI (not yet observed in repo — no `.github/workflows` or equivalent was found in this audit; recommend adding) | Gate every PR | Recommended: containerized `make test-unit && make test-integration` on every push; `make test-e2e` nightly once E2E suite exists |
| Staging | Pre-prod validation, E2E + load tests | Full `docker-compose.yml` stack on a shared host, or (post-Phase-2) an AWS `envs/staging` Terraform workspace |

**Gap flagged for follow-up (not in scope to fix here):** no CI pipeline configuration was found in the repository during this audit. Recommend this be the first infrastructure item addressed alongside Phase 1, since the existing ~470 tests provide no regression protection without automated execution on every change.

## 3. Test architecture for Phase 1 gap-closure work (new)

Each Phase 1 item from `SOLUTION_ARCHITECTURE.md` §3.2/§3.4 gets tests at the layer where the risk actually lives:

| Phase 1 change | Primary test layer | Why |
|---|---|---|
| Gmail/Drive connectors, image OCR parser | Unit (parser logic, mocked API responses) + one service-integration smoke test per connector | External API surfaces are best isolated with mocks; one real-credential integration test gated behind a CI secret, run nightly not per-PR |
| Memo approval workflow | Service integration (status transitions) + cross-service integration (Kafka event fires `vc.approval.requested`) | State machine correctness matters most at the API boundary; event propagation needs a real broker |
| Approval audit trail document linkage | Unit (schema/model) + service integration (round-trip via API) | Simple data-shape correctness |
| Approval notifications (real dispatch) | Unit (template rendering) + integration with a test SMTP/Slack sandbox, never a real send in CI | Avoid flaky/costly external calls in the default suite |
| Agent-runtime human checkpoints | Cross-service integration (pause → external resume call → workflow completes) | This is exactly the kind of multi-step state bug that only shows up integration-level |
| Financial stage benchmarks | Unit (lookup logic) + data-quality test (benchmark table freshness/coverage) | Benchmark data correctness is a data-quality concern, not just code correctness |
| Market-intel GitHub/HN signals | Unit (mocked API) + contract test (schema of enrichment payload) | New external dependency surface |
| Risk continuous scanning | Cross-service integration (scheduler fires → risk re-scan → event emitted) | Time-based/triggered behavior needs an integration harness |
| Eval `DealOutcome` + signal correlation | Unit (correlation math) + service integration (API) + a dedicated **cross-tenant isolation test** since it's new PII-adjacent data | New sensitive data model, isolation must be proven not assumed |
| Startup tenant sandboxing (`startup-sandbox:<id>` + RAG exclusion) | **Security-layer test is mandatory here** — dedicated cross-tenant leakage suite: create data in a startup-sandbox tenant, assert zero visibility from a VC-firm-tenant query across RAG, entity graph, screening, memo | This is the single highest-risk area for Phase 1 — a leak here is a customer-trust-ending bug |
| Second identity boundary (Keycloak realm/client + `user_type`) | Unit (JWT claim parsing) + integration (real Keycloak container, both client configs) + security (forbidden-route enforcement, matching `AWS_DEPLOYMENT.md` §7's explicit 403 list) | AuthZ boundary correctness |
| `frontend-startup/` app | Component tests (if a frontend test framework is added — none was found in `frontend/`) + E2E (Playwright) covering upload → score → feedback happy path | New user-facing surface, most bugs will be visual/flow bugs, best caught by E2E |

## 4. Non-functional test scope

| Concern | Approach | Status |
|---|---|---|
| Performance/load | `k6` scripts against ingestion (large PDF), RAG retrieval (concurrent queries), screening (batch scoring) | Not yet built — dependency present, scripts absent |
| Multi-tenant data isolation | Dedicated security suite (§3 above) | Not yet built — highest priority new suite |
| LLM output quality/regression | `eval` service's own RAGAS scoring, run against a fixed golden dataset before/after prompt changes | Partially exists (eval service itself); needs a CI-wired regression gate |
| Cost regression (LLM spend) | `eval` service's cost tracker (`core/cost_tracker.py`) exposed at `/v1/metrics/summary`; add a CI budget-check step post-load-test | Data exists, no automated gate yet |
| Resilience (Kafka/DB outage handling) | Chaos-style integration tests (kill container mid-test via `testcontainers`) | Not observed in current suite; recommend adding for `agent-runtime` and `entity`/`rag` Kafka consumers specifically |

## 5. Tooling summary (installed vs. needed)

| Tool | Status | Used for |
|---|---|---|
| pytest, pytest-asyncio, pytest-mock, pytest-cov | Installed (`requirements-dev.txt`) | Unit + integration |
| testcontainers[postgres,kafka] | Installed | Integration |
| httpx | Installed | API-level test client |
| faker, factory-boy | Installed | Test data generation |
| ruff, mypy | Installed | Static quality gate (not test execution, but part of `make lint`) |
| playwright | Installed, **unused** (0 tests reference it) | Intended for E2E — needs actual test files |
| k6 | Installed, **unused** (0 scripts found) | Intended for load — needs actual scripts |
| CI runner config | **Not found in repo** | Needed to make any of this enforceable on every change |
| Contract-testing tool (e.g. `schemathesis`) | Not installed | Recommended addition for Phase 1's new inter-service event contracts |
