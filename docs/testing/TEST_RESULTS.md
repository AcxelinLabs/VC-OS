# VC-OS — Test Results

## Update 2026-11-15 — unit and API-level runs after F01/SYS fixes (live)

Environment: Windows 11, Python 3.14.6, project venv `.venv` (`pip install -e ./shared` + each service's third-party dependencies). Each suite run from its own service directory; `ANTHROPIC_API_KEY` set to a dummy (no model calls are made). **No Docker daemon** — no Postgres/Kafka/Qdrant/Neo4j/Keycloak, so no database, RLS, broker or end-to-end tests ran.

| Suite | Command | Result |
|---|---|---|
| shared | `pytest tests` | **29 passed** |
| iam | `pytest tests/unit` | **40 passed** |
| eval | `pytest tests/unit` | **47 passed** |
| ingestion | `pytest tests/unit` | **64 passed** |
| rag | `pytest tests/unit` | **52 passed** |
| agent-runtime | `pytest tests/unit` | **40 passed** |
| agent-runtime | `pytest tests/integration/test_workflow_tenant_api.py` | **4 passed** |
| **Total** | | **276 passed, 0 failed** |

Before the fixes, the same suites had 13 failures: shared 1 (SYS-T02 fixture), eval 4 (SYS-T16 logging), rag 1 (SYS-T17 chunker), agent-runtime 4 (SYS-T15 handler dispatch), plus 3 failures in iam's JWT tests introduced by F01-T07 and fixed in the same task. Evidence and per-task records: `specs/features/F01-tenant-isolation/tasks.md`, `specs/system/tasks.md`.

Not run (dependencies not installed or infrastructure needed): entity, screening, market-intel, financial, memo, portfolio, risk, approval unit suites in this venv; all `tests/integration` suites that need databases; `tests/e2e` (empty). The portfolio and financial results in §2 below are from 2026-07-13.

---

**Date:** 2026-07-13
**Companion documents:** [GAP_ANALYSIS.md](../GAP_ANALYSIS.md), [SOLUTION_ARCHITECTURE.md](../SOLUTION_ARCHITECTURE.md), [TEST_ARCHITECTURE.md](TEST_ARCHITECTURE.md), [TEST_PLAN.md](TEST_PLAN.md), [TEST_CASES.md](TEST_CASES.md)

## 1. What this document is

This is a **partial, real execution** report, not a simulation. The environment available for this audit had **no running Docker daemon** (`docker ps` failed: `open //./pipe/docker_engine: the system cannot find the file specified`) and **no pre-installed per-service Python dependencies**. Full execution of `make test-unit` / `make test-integration` (which assumes `make setup-dev` plus `make infra-up` have already run) was not possible in this session.

Rather than fabricate results for suites that were not run, this document is split into:

- **§2 — Actually executed** (real `pytest` runs performed live during this audit, with full console output preserved).
- **§3 — Attempted but blocked**, with the exact root cause, to demonstrate the real environment-setup barrier.
- **§4 — Not executed**, inventoried from static code audit (see `GAP_ANALYSIS.md` §F for how these counts were derived), with exact reproduction commands so a properly provisioned environment (or CI) can fill this in.
- **§5 — Gap-closure and security test cases**, all correctly `NOT RUN — BLOCKED`, because the underlying Phase 1 code in `SOLUTION_ARCHITECTURE.md` §3 has not been built yet. These cannot pass or fail until that code exists.

## 2. Actually executed (live, this session)

### 2.1 `shared/tests/test_llm_router.py` — 5 passed, 1 failed

Command: `python -m pytest shared/tests/test_llm_router.py -v --tb=short` (from repo root, `ANTHROPIC_API_KEY` set to a dummy value for import purposes — no real API calls made, `anthropic.Anthropic` client is mocked).

| Test | Result |
|---|---|
| `test_extraction_routes_to_ollama` | **FAILED** |
| `test_classification_routes_to_ollama` | PASSED |
| `test_analysis_routes_to_claude_sonnet` | PASSED |
| `test_ic_memo_routes_to_claude_opus` | PASSED |
| `test_system_prompt_passed_to_claude` | PASSED |
| `test_system_prompt_passed_to_ollama` | PASSED |

**Defect found (real, reproducible):** `test_extraction_routes_to_ollama` fails with `AssertionError: assert 'ollama-result' == 'extracted'`. Root cause is in the **test fixture**, not production code: `shared/tests/test_llm_router.py:16` defines `mock_post.return_value = MagicMock(json=lambda: {"response": "ollama-result"})` — a plain lambda, not a `MagicMock`. The test then tries `mock_post.return_value.json.return_value = {"response": "extracted"}` (line 22), which sets an unused attribute on the lambda object rather than changing its return value, since a lambda ignores `.return_value`. Calling `resp.json()` still executes the original lambda body and returns `{"response": "ollama-result"}` from the fixture default. This latent bug only surfaces in this one test because it's the only test in the file that asserts on the *value* returned from the mocked Ollama response rather than just that the mock was called. **Recommended fix:** change the fixture to `MagicMock(json=MagicMock(return_value={"response": "ollama-result"}))`, or have each test set `mock_post.return_value.json.return_value` on a real `MagicMock`. This is a test-code defect with zero production impact — `shared/llm/client.py`'s actual routing logic is correctly exercised and confirmed correct by the other 5 passing tests, which matches the router logic documented in `SOLUTION_ARCHITECTURE.md` §2.2.

### 2.2 `services/financial/tests/unit/test_anomaly_detector.py` — 9 passed, 0 failed

Command: `python -m pytest tests/unit/test_anomaly_detector.py -v --tb=short` (from `services/financial/`). No external dependencies required — `AnomalyDetector` is pure Python (`dataclasses` only).

All 9 tests passed: runway-critical, runway-ok, burn-spike-triggered, burn-spike-not-triggered, revenue-cliff, CAC-jump, churn-spike, no-anomalies-healthy, no-anomalies-no-previous-data. This independently **confirms Gap D6** from `GAP_ANALYSIS.md`: the tests pass because they assert against the same hardcoded constants (`RUNWAY_CRITICAL_MONTHS=6`, `BURN_SPIKE_THRESHOLD=0.25`, etc.) that are the actual gap — the tests are internally consistent and correct for the code as written, but none of them test stage-aware benchmarking because that capability doesn't exist yet.

### 2.3 `services/portfolio/tests/unit/{test_health_scorer,test_alert_engine}.py` — 13 passed, 0 failed

Command: `python -m pytest tests/unit/test_health_scorer.py tests/unit/test_alert_engine.py -v --tb=short` (from `services/portfolio/`).

All 13 tests passed: weighted health-score composition (financial/growth/team/market), missing-data defaults, score clamping to [0,100], and 7 alert-engine scenarios (runway, burn multiple, churn, ARR decline, custom thresholds, exec-departure regex detection, no-false-positives-on-healthy-metrics). This independently **confirms TC-REG-15 and TC-REG-16** and corroborates the audit finding that `portfolio` is one of the more solidly-built services with no scope gaps.

**Session total (live execution): 27 passed, 1 failed (test-fixture bug, not a product defect), 0 errors, across 3 of the 13 services' unit suites.**

## 3. Attempted but blocked — environment dependency gap

### 3.1 `services/screening/tests/unit/{test_scorecard_engine,test_rules_engine}.py` — collection error

Command: `python -m pytest tests/unit/test_scorecard_engine.py tests/unit/test_rules_engine.py -v --tb=short` (from `services/screening/`).

Result: **2 collection errors, 0 tests run.**

```
ModuleNotFoundError: No module named 'shared'      (test_scorecard_engine.py, via app/core/scorecard_engine.py importing shared.llm.client)
ModuleNotFoundError: No module named 'sqlalchemy'  (test_rules_engine.py, via app/models/startup.py)
```

**Root cause:** these tests require the service's own `pyproject.toml` dependencies (`sqlalchemy`, etc.) and the monorepo-local `shared` package to be installed/importable, which only happens after `make setup-dev` and each service's own dependency install (`uv pip install -e .` per service, implied by the per-service `pyproject.toml` files but not run in this session). This is expected — it is not a code defect, it demonstrates the real setup cost of running the full suite, which the reproduction steps in §4 below make explicit.

**This is also a concrete recommendation**: `shared` is not installed as an editable package anywhere the audit could find (no top-level `pyproject.toml`/`setup.py` wiring `shared` into each service's environment beyond `pyproject.toml` dependency declarations that were not verified to reference it by path). Confirming that every service's dependency manifest correctly resolves `shared` (e.g. via a path dependency or a monorepo workspace tool) should be a Track 0 action item before the first CI run is wired up — see `TEST_ARCHITECTURE.md` §2.4.

## 4. Not executed — full suite inventory (static audit only, reproduction steps provided)

These counts come from reading the test files during the four parallel codebase audits (not from running them), cross-checked against §2/§3 above where overlap exists. **Status column reflects code-audit confidence that these are real, substantive tests (not skeletons) — it does NOT mean they were run and passed.**

| Service | Unit tests | Integration tests | Static-audit status | Live-run status |
|---|---|---|---|---|
| ingestion | ~41 | ~8 | Real, substantive | Not run |
| entity | ~18 | ~8 | Real, substantive | Not run |
| rag | ~45 | ~10 | Real, substantive | Not run |
| screening | ~20+ | included above | Real, substantive | **Blocked** — see §3.1 |
| market-intel | ~17 | included above | Real, substantive | Not run |
| financial | ~38 | ~3 | Real, substantive | **Partially run** — 9/9 passed, see §2.2 |
| memo | ~17 | included above | Real, substantive | Not run |
| risk | ~24 | included above | Real, substantive | Not run |
| portfolio | 15 | 3 | Real, substantive | **Partially run** — 13/13 passed, see §2.3 |
| approval | 13 | 3 | Real, substantive | Not run |
| agent-runtime | 31 | **0** (empty dir) | Real (unit); **integration suite is empty — Gap E2** | Not run |
| iam | 40 | 10 | Real, substantive, best-covered of the "5" | Not run |
| eval | 44 | 10 | Real, substantive, best-covered overall | Not run |
| shared | 6 | n/a | Real | **Fully run** — 5/6 passed, see §2.1 |
| tests/integration (top-level) | n/a | 96 | Real, 3 phase files (561/756/676 lines) | Not run |
| tests/e2e | n/a | **0** (empty placeholder) | **Gap E1 — no tests exist to run** | N/A |

**Reproduction steps for a full live run** (for the next environment with Docker + network access):

```bash
make setup-dev          # installs uv, dev tooling, copies .env.example -> .env
# then, per service, install service-local deps (not automated by a single Makefile target
# today — recommend adding one; see TEST_ARCHITECTURE.md §2.4 CI gap):
#   cd services/<name> && pip install -e ".[dev]"
make infra-up            # Postgres, Redis, Kafka, Qdrant, Neo4j, Keycloak, Temporal
make test-unit            # all 13 services' tests/unit + shared/tests
make test-integration    # tests/integration (top-level) + implicitly exercises service integration suites
make test-e2e             # currently a no-op — tests/e2e/ is empty (Gap E1)
```

## 5. Gap-closure and security test cases (from TEST_CASES.md §2–3)

**All `TC-GAP-*` and `TC-SEC-*` cases: status = NOT RUN — BLOCKED (underlying code not yet implemented).**

These test cases describe the target behavior for Phase 1 gap-closure work defined in `SOLUTION_ARCHITECTURE.md` §3. As of this audit date, none of the corresponding production code exists (confirmed by the same four-agent audit that produced `GAP_ANALYSIS.md`) — e.g. there is no memo-approval endpoint to call for TC-GAP-D2-01, no `startup-sandbox:<id>` tenant model to test for TC-SEC-01. Attempting to run these now would only prove the absence already documented in `GAP_ANALYSIS.md`; they are listed here as the acceptance criteria to re-run once each Phase 1 item ships, per the track structure in `TEST_PLAN.md` §4.

| Test case group | Count | Status |
|---|---|---|
| TC-GAP-D1 (connectors/OCR) | 5 | NOT RUN — BLOCKED |
| TC-GAP-D2 (memo approval) | 5 | NOT RUN — BLOCKED |
| TC-GAP-D3/D4 (approval trail/notifications) | 4 | NOT RUN — BLOCKED |
| TC-GAP-D5 (agent-runtime checkpoints) | 4 | NOT RUN — BLOCKED |
| TC-GAP-D6 (financial benchmarks) | 3 | NOT RUN — BLOCKED |
| TC-GAP-D7 (market-intel signals) | 3 | NOT RUN — BLOCKED |
| TC-GAP-D8 (risk scanning) | 3 | NOT RUN — BLOCKED |
| TC-GAP-D9 (eval outcomes) | 4 | NOT RUN — BLOCKED |
| TC-SEC-01–10 (tenant isolation) | 10 | NOT RUN — BLOCKED |
| TC-E2E-01–04 | 4 | NOT RUN — BLOCKED (`tests/e2e/` empty; `frontend-startup/` doesn't exist) |
| TC-PERF-01–03 | 3 | NOT RUN — BLOCKED (no k6 scripts exist) |

## 6. Summary & recommendations

1. **Live-executed evidence (27/28 pass, 96%) corroborates the static audit's headline finding**: the existing codebase is genuinely well-built and well-tested where features exist. The one live failure was a test-fixture bug, not a product bug.
2. **The screening-service collection failure (§3.1) is an actionable environment gap**, independent of the feature-scope gaps in `GAP_ANALYSIS.md` — recommend a documented, single-command per-service dev-install step be added to `Makefile` (e.g. `make setup-services`) so `make test-unit` is reliably runnable from a clean checkout without manual `pip install -e .` per service.
3. **`tests/e2e/` being empty and `agent-runtime/tests/integration/` being empty are the two concrete, zero-ambiguity test-suite gaps** or found by this audit (Gap E1, E2) — recommend these are Track 3a's first and Track 1's agent-runtime work's first deliverables respectively, not deferred.
4. **No CI configuration was found in the repository.** Until one exists, none of the ~470 real tests catalogued here — including the 27 confirmed-passing live in this session — protect against regressions on every commit. This is the highest-leverage, lowest-effort recommendation from the entire audit.
5. Re-run this document (§5 table) after each Phase 1 item ships, converting `NOT RUN — BLOCKED` rows to real pass/fail results, following the track order in `TEST_PLAN.md` §4–5 (tenant isolation and regression baseline are P0).
