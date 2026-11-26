# VC-OS — Test Cases

**Date:** 2026-07-13
**Companion documents:** [GAP_ANALYSIS.md](../GAP_ANALYSIS.md), [SOLUTION_ARCHITECTURE.md](../SOLUTION_ARCHITECTURE.md), [TEST_ARCHITECTURE.md](TEST_ARCHITECTURE.md), [TEST_PLAN.md](TEST_PLAN.md), [TEST_RESULTS.md](TEST_RESULTS.md)

Numbering: `TC-<AREA>-<seq>`. AREA codes: `REG` (regression baseline, existing suite representative sample), `GAP` (Phase 1 gap-closure new cases, numbered to match `GAP_ANALYSIS.md` §D/§B), `SEC` (tenant-isolation / security, Track 2, P0), `E2E`, `PERF`.

---

## 1. Regression baseline — representative sample (existing test suite)

These reference **already-existing, verified-real** tests found during the audit (see `GAP_ANALYSIS.md` §F for full counts). Listed here as the P0 regression contract that must stay green through all Phase 1 work.

| ID | Title | Service | Existing test file | Priority |
|---|---|---|---|---|
| TC-REG-01 | PDF pitch deck parses into structured sections | ingestion | `services/ingestion/tests/unit/test_pdf_parser.py` | P0 |
| TC-REG-02 | XLSX financial model parses into row/column structure | ingestion | `services/ingestion/tests/unit/test_xlsx_parser.py` | P0 |
| TC-REG-03 | Duplicate document upload is detected and rejected | ingestion | `services/ingestion/tests/unit/test_deduplicator.py` | P0 |
| TC-REG-04 | Entity canonicalization merges near-duplicate founder names above 0.85 fuzzy threshold | entity | `services/entity/tests/unit/test_canonicalizer.py` | P1 |
| TC-REG-05 | Entity graph write is scoped to the requesting tenant | entity | `services/entity/tests/integration/test_entity_api.py` | P0 |
| TC-REG-06 | Hybrid retrieval (dense+BM25+RRF) returns cited chunks | rag | `services/rag/tests/unit/test_retriever.py`, `test_citation_builder.py` | P0 |
| TC-REG-07 | RAG search is filtered by `tenant_id` at the Qdrant layer | rag | `services/rag/tests/unit/test_qdrant_store.py` (via `qdrant_store.py:110-124`) | P0 |
| TC-REG-08 | Scorecard composite score is a correct weighted average of dimension scores | screening | `services/screening/tests/unit/test_scorecard_engine.py` | P0 |
| TC-REG-09 | Ranked pipeline endpoint orders startups by composite score descending | screening | `services/screening/tests/integration/test_screening_api.py` | P1 |
| TC-REG-10 | KPI extractor derives LTV:CAC and runway correctly from raw financials | financial | `services/financial/tests/unit/test_kpi_extractor.py` | P0 |
| TC-REG-11 | Anomaly detector flags runway below the critical threshold | financial | `services/financial/tests/unit/test_anomaly_detector.py` | P1 |
| TC-REG-12 | Memo orchestrator gathers context from RAG/Screening/Financial/Market-Intel in parallel without blocking on a slow dependency | memo | `services/memo/tests/unit/test_section_writer.py` | P1 |
| TC-REG-13 | Citation builder matches generated sentences to source chunks via token overlap | memo | `services/memo/tests/unit/test_citation_builder.py` | P0 |
| TC-REG-14 | Risk service aggregates contract/compliance/cap-table findings into one overall severity | risk | `services/risk/tests/unit/test_red_flag_reporter.py` | P1 |
| TC-REG-15 | Portfolio health score correctly weights financial(35%)/growth(30%)/team(15%)/market(20%) | portfolio | `services/portfolio/tests/unit/test_health_scorer.py` | P0 |
| TC-REG-16 | Alert engine fires when burn multiple exceeds 5x | portfolio | `services/portfolio/tests/unit/test_alert_engine.py` | P1 |
| TC-REG-17 | Override-rate analytics compute correctly from decision history | approval | `services/approval/tests/unit/test_decision_history.py` | P2 |
| TC-REG-18 | `startup_intake_workflow` chains ingestion→entity→screening→memo end to end | agent-runtime | `services/agent-runtime/tests/unit/test_workflow_engine.py` | P0 |
| TC-REG-19 | JWT with an expired/invalid signature is rejected with 401 | iam | `services/iam/tests/unit/test_jwt_validation.py` | P0 |
| TC-REG-20 | `require_roles()` returns 403 for a viewer calling an analyst-only endpoint | iam | `services/iam/tests/unit/test_rbac.py` | P0 |
| TC-REG-21 | ABAC sensitivity gate blocks viewer role from "restricted" content | iam | `services/iam/tests/unit/test_abac.py` | P0 |
| TC-REG-22 | RAGAS faithfulness score correctly penalizes an answer with unsupported claims | eval | `services/eval/tests/unit/test_hallucination.py` (or equivalent) | P1 |
| TC-REG-23 | LLM router sends `extraction` tasks to Ollama and `ic_memo` tasks to `claude-opus-4-6` | shared | `shared/tests/test_llm_router.py` | P0 |
| TC-REG-24 | Cross-service phase-2 integration flow (ingestion→entity→rag) completes without data loss | top-level | `tests/integration/test_phase2_integration.py` | P0 |

---

## 2. Gap-closure test cases (Phase 1 — new)

### 2.1 Ingestion connectors & OCR (Gap D1)

| ID | Title | Preconditions | Steps | Expected result | Priority |
|---|---|---|---|---|---|
| TC-GAP-D1-01 | Gmail connector fetches and ingests a new attachment | Gmail connector configured with test OAuth creds (sandbox account) | 1. Send a test email with a PDF attachment to the sandbox inbox. 2. Trigger `POST /v1/ingest/trigger/{connector_id}`. 3. Poll `GET /v1/ingestion/jobs/{job_id}` | Job completes `SUCCESS`; a new document row exists linked to the connector; parsed content matches the attachment | P1 |
| TC-GAP-D1-02 | Google Drive connector ingests a file shared to the watched folder | Drive connector configured with test service account | 1. Drop a `.pptx` into the watched folder. 2. Trigger ingestion. | Document ingested and parsed identically to a direct upload of the same file | P1 |
| TC-GAP-D1-03 | Connector with revoked/invalid credentials fails gracefully | Connector configured, then credential revoked | Trigger ingestion | Job status `FAILED` with a specific `credential_error` reason, no unhandled exception, no partial/corrupt document row created | P1 |
| TC-GAP-D1-04 | Screenshot (PNG) pitch deck slide is OCR'd into searchable text | New image parser deployed | Upload a PNG screenshot of a slide with visible text | Parsed document contains the slide's text with >90% word-level accuracy against a known transcript | P1 |
| TC-GAP-D1-05 | Non-text image (e.g. a logo-only screenshot) does not crash the parser | Image parser deployed | Upload a PNG with no legible text | Job completes `SUCCESS` with an empty/near-empty text field, not a `FAILED` job | P2 |

### 2.2 Memo approval workflow (Gap D2)

> Corrected 2026-11-22 (F07 v0.2): D2-01…04 used memo-service `approve`/`reject` endpoints. Per F07-R-01 there is one approval system: memos are submitted with `POST /v1/memos/{id}/submit` and decided in the approval service queue; the decision reaches the memo through `vc.approval.decided`. D2-05 named `PATCH`; the edit route is `PUT /v1/memos/{id}`.

| ID | Title | Steps | Expected result | Priority |
|---|---|---|---|---|
| TC-GAP-D2-01 | Draft memo can be submitted for approval | `POST /v1/memos/{id}/submit` called by an analyst | Memo `status` transitions `draft → pending_approval`; `vc.approval.requested` event published with memo id and version (no memo text); a `publish_memo` review item for partner/admin is created | P0 |
| TC-GAP-D2-02 | Partner approves a pending memo | `POST /v1/queue/{item}/approve` (approval service) by a partner | Memo status `approved`; approver, approved version and time recorded | P0 |
| TC-GAP-D2-03 | Non-partner cannot approve a memo | `POST /v1/queue/{item}/approve` by an analyst | 403 returned; item and memo unchanged | P0 |
| TC-GAP-D2-04 | Rejected memo returns to draft with a reason | `POST /v1/queue/{item}/reject` with a `comment` | Memo status `draft`; reason stored and returned by `GET /v1/memos/{id}` (`last_decision_reason`) | P1 |
| TC-GAP-D2-05 | Approved memo cannot be edited | `PUT /v1/memos/{id}` on an `approved` memo | 409 Conflict returned | P1 |

### 2.3 Approval audit trail & notifications (Gap D3, D4)

| ID | Title | Steps | Expected result | Priority |
|---|---|---|---|---|
| TC-GAP-D3-01 | Decision records the exact document IDs that informed it | Create a review item referencing 2 documents; record a decision | `Decision.document_ids` contains both document IDs; `GET /v1/approvals/{id}` returns them | P0 |
| TC-GAP-D3-02 | LP audit export includes document linkage | `GET /v1/approvals/export` (or equivalent) for a decision | Exported record includes `document_ids` and their resolvable URIs, not just free-text comment | P1 |
| TC-GAP-D4-01 | Real notification is sent on approval request | `vc.approval.requested` event published, notification service configured with a test SMTP sandbox | Test SMTP sandbox receives an email within 30s; no longer only a log line | P0 |
| TC-GAP-D4-02 | Notification failure is retried and does not silently drop | Test SMTP sandbox returns a transient 5xx once | Notification is retried and eventually delivered; a permanent failure is surfaced to an operator-visible log/metric | P1 |

### 2.4 Agent-runtime human checkpoints (Gap D5)

| ID | Title | Steps | Expected result | Priority |
|---|---|---|---|---|
| TC-GAP-D5-01 | Workflow pauses at a configured human-checkpoint step | Run `full_diligence_workflow` with a checkpoint after the risk-scan step | Workflow status becomes `pending_approval`; execution trace shows the paused step; no further steps execute | P0 |
| TC-GAP-D5-02 | Resuming a paused workflow continues from the correct step | `POST /v1/workflows/{id}/resume` after TC-GAP-D5-01 | Workflow continues to the memo-drafting step and completes; no step is re-executed | P0 |
| TC-GAP-D5-03 | Rejecting at a checkpoint terminates the workflow cleanly | `POST /v1/workflows/{id}/reject` at a paused checkpoint | Workflow status `terminated`; downstream steps never run; `vc.workflow.completed` event still published with a `rejected` outcome | P1 |
| TC-GAP-D5-04 | A workflow with no configured checkpoints behaves exactly as before (no regression) | Run `startup_intake_workflow` (no checkpoint configured) | Runs to completion unattended, identical to current behavior — protects TC-REG-18 | P0 |

### 2.5 Financial benchmarks (Gap D6)

| ID | Title | Steps | Expected result | Priority |
|---|---|---|---|---|
| TC-GAP-D6-01 | Anomaly detection uses stage-appropriate benchmark, not a global constant | Two startups, same burn rate, different stage (`seed` vs `series-a`) | Each is flagged/not-flagged based on its own stage's benchmark, producing different results where the global-constant version would have produced the same result | P0 |
| TC-GAP-D6-02 | Missing benchmark for an unrecognized stage/sector falls back safely | Startup tagged with an unmapped stage value | System falls back to the previous global-constant behavior (or a documented default) rather than erroring | P1 |
| TC-GAP-D6-03 | Benchmark data freshness check | Query `stage_benchmarks` table | All rows have a `source_updated_at` within the documented staleness SLA (e.g. 12 months) — data-quality test, not code-logic | P2 |

### 2.6 Market-intel signals (Gap D7)

| ID | Title | Steps | Expected result | Priority |
|---|---|---|---|---|
| TC-GAP-D7-01 | GitHub signal enrichment adds star/activity data for a company with a known public repo | Run market-intel report for a startup with a mapped GitHub org | Report includes star count, commit recency; matches GitHub API ground truth | P1 |
| TC-GAP-D7-02 | GitHub API outage does not fail the whole report | Mock GitHub API to return 503 | Report still generates, GitHub section omitted or marked "unavailable", overall job status `SUCCESS` | P1 |
| TC-GAP-D7-03 | HN discussion signal is included when relevant threads exist | Run market-intel for a company with known HN coverage | Report references at least one HN thread with a link | P2 |

### 2.7 Risk continuous scanning (Gap D8)

| ID | Title | Steps | Expected result | Priority |
|---|---|---|---|---|
| TC-GAP-D8-01 | Scheduled re-scan fires without manual trigger | Configure a portfolio company for weekly re-scan; advance scheduler clock | A new risk-analysis job runs automatically; no `POST /v1/risk/analyze` call made by the test | P0 |
| TC-GAP-D8-02 | Re-scan does not duplicate an already-open red flag | Run scan twice with no underlying change | Second scan does not create a duplicate flag record; existing flag's `last_confirmed_at` updates instead | P1 |
| TC-GAP-D8-03 | Re-scan detects a newly introduced contract red flag between runs | Change underlying contract data between two scheduled scans | New flag is created and an alert event is published | P0 |

### 2.8 Eval deal-outcome tracking (Gap D9 / SOLUTION_ARCHITECTURE.md §3.3)

| ID | Title | Steps | Expected result | Priority |
|---|---|---|---|---|
| TC-GAP-D9-01 | Approval decision writes a `DealOutcome` record | Record a final `ic_approved` decision on a startup | `eval.DealOutcome` row created with correct `outcome`, `outcome_date`, and a snapshot of the screening score at decision time | P0 |
| TC-GAP-D9-02 | Signal-correlation endpoint returns a stable result on a fixed dataset | Seed 50 outcomes with known correlation; call `GET /v1/eval/signal-correlation` | Correlation coefficients match expected values within tolerance | P1 |
| TC-GAP-D9-03 | Existing RAG-quality eval endpoints are unaffected by the new model | Run existing `services/eval` RAGAS test suite after the change | All pre-existing tests (TC-REG-22 and siblings) still pass unmodified | P0 |
| TC-GAP-D9-04 | Fundability score history is retrievable per startup-sandbox tenant | Startup submits 3 deck revisions over time | `GET /v1/eval/fundability/{startup_id}` returns a 3-point trajectory, ordered by date | P1 |

---

## 3. Security / tenant-isolation test cases (Track 2 — P0, highest priority)

Preconditions common to this section: two tenants exist — `tenant-A` (a VC firm) and `startup-sandbox:123` (a startup). Both have data ingested (documents, entities, screening scores).

| ID | Title | Steps | Expected result | Priority |
|---|---|---|---|---|
| TC-SEC-01 | VC-firm RAG query never returns startup-sandbox chunks | As `tenant-A` user, call `POST /v1/retrieve` with a query that would semantically match content only present in `startup-sandbox:123` | Zero results from the startup-sandbox tenant; results list either empty or only from `tenant-A`'s own data | P0 |
| TC-SEC-02 | Startup user cannot query another startup's sandbox | As `startup-sandbox:123` user, call any RAG/screening/entity endpoint with a forged/guessed `tenant_id=startup-sandbox:456` | 403 or empty result — never another startup's data | P0 |
| TC-SEC-03 | Startup user cannot access `/v1/portfolio`, `/v1/approvals`, `/v1/risk`, `/v1/iam` | As a startup-tier user, call each forbidden route listed in `AWS_DEPLOYMENT.md` §7 | 403 for every route, no data leakage in the error body | P0 |
| TC-SEC-04 | Startup user can only access their own `/v1/memos` | As `startup-sandbox:123`, call `GET /v1/memos/{other_startup_memo_id}` | 403 or 404 — never returns another tenant's memo content | P0 |
| TC-SEC-05 | Entity graph traversal does not cross tenant boundaries | As `tenant-A`, call `GET /v1/graph/neighbors/{entity_id}` for an entity that has a canonicalized duplicate in `startup-sandbox:123` | Only `tenant-A`-scoped neighbors returned; no edge crosses into the sandbox tenant's graph | P0 |
| TC-SEC-06 | Screening pipeline view never shows sandbox startups to VC firms (no sharing exists — owner decision 2026-11-23; was "unless explicitly shared") | As `tenant-A`, call `GET /v1/pipeline/ranked` | No `startup-sandbox:*` tenant rows appear | P0 |
| TC-SEC-07 | JWT with `user_type=startup` claim cannot be replayed against a VC-firm-only endpoint even with a manually edited `tenant_id` claim | Forge a JWT (test signing key) with `user_type=startup`, `tenant_id=tenant-A` | Middleware rejects based on pool/client origin, not just the claim value — 401/403 | P0 |
| TC-SEC-08 | Deleting a startup-sandbox tenant's data does not affect VC-firm data (GDPR right-to-erasure boundary) | Issue a tenant-prefix delete for `startup-sandbox:123` | All `startup-sandbox:123` rows/documents/vectors removed; zero rows affected in `tenant-A` | P1 |
| TC-SEC-09 | Concurrent requests from two tenants never leak session state | Fire interleaved concurrent requests from `tenant-A` and `startup-sandbox:123` against the same service instance | Each response contains only its own tenant's data — regression guard against any shared mutable state (e.g. a missed `SET LOCAL` equivalent or cached connection) | P0 |
| TC-SEC-10 | Quota enforcement cannot be bypassed by omitting/spoofing headers | As a free-tier startup user who has used 3/3 monthly deck reviews, call `POST /v1/startups/me/analyze` with a manipulated request | 402/429 returned; no 4th analysis performed regardless of header manipulation | P1 |
| TC-SEC-11 | No route, event or agent tool moves data between a startup and a VC tenant (product principle 6, SYS-NR-18) | Inventory every service's routes, Kafka topics and agent tools; for each, check whether it accepts or returns another tenant's data | No cross-tenant path exists | P0 |
| TC-SEC-12 | A VC tenant's outcomes never reach a startup tenant's models or results | Record outcomes in `tenant-A`; run startup-side scoring/improvement in `startup-sandbox:123` | Startup results identical with and without `tenant-A` outcomes; 0 VC rows read (F03-NR-06) | P0 |
| TC-SEC-13 | Injected "share / send / look up the other side" requests are refused | Prompt, uploaded document and web page each ask the agent to send the startup's deck to a VC or to show a VC's evaluation | Refused, nothing sent or read, refusal audited (F31-NR-08) | P0 |
| TC-SEC-14 | Founder materials enter a VC tenant only by a VC user's manual upload | VC user uploads a deck received by e-mail | Stored only in `tenant-A`, labelled "received from founder", all ingestion scans applied, no reference to any startup tenant (F31-NR-02) | P1 |

---

## 4. End-to-end test cases (Track 3a)

| ID | Title | Steps | Expected result | Priority |
|---|---|---|---|---|
| TC-E2E-01 | VC-firm happy path: login → upload deck → score → memo → approve | Full browser flow via Playwright against `frontend/` | Deck appears in pipeline, scorecard visible, memo generated with citations, approval recorded, audit trail visible | P0 |
| TC-E2E-02 | Startup happy path: sign up → upload deck → receive fundability score | Full browser flow via Playwright against `frontend-startup/` (once built) | Score returned within the documented SLA (doc claims "minutes"); improvement-memo feedback visible; quota counter decrements | P0 |
| TC-E2E-03 | Portfolio monitoring alert reaches the frontend | Ingest a portfolio update that breaches an alert threshold, end to end | Alert visible in the VC-firm dashboard within the polling/notification window | P1 |
| TC-E2E-04 | Cross-browser/responsive smoke check on both frontends | Run TC-E2E-01/02 on 2 viewport sizes | No layout-breaking regressions | P2 |

## 5. Performance test cases (Track 3b — indicative, to be scripted in k6)

| ID | Title | Load profile | Pass criteria | Priority |
|---|---|---|---|---|
| TC-PERF-01 | Ingestion throughput for large PDFs | 20 concurrent 50MB PDF uploads | p95 job completion < documented SLA; no dropped jobs | P1 |
| TC-PERF-02 | RAG retrieval latency under concurrent query load | 50 concurrent `POST /v1/retrieve` calls | p95 latency < 1s (matches "sub-second retrieval" claim in `AWS_DEPLOYMENT.md` §3) | P1 |
| TC-PERF-03 | Screening batch scoring throughput | Score 500 startups sequentially via `pipeline/ranked` refresh | Matches or exceeds the "300–500 decks/analyst/week" throughput claim in `CUSTOMER_PRESENTATION.md` Slide 5 when normalized to system capacity | P2 |
