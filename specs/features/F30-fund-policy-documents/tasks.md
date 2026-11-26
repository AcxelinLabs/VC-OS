# F30 Fund Policy Documents — Tasks

**Status:** v0.3 (2026-11-22) · owner approved starting with the three gap fixes (T12, T13) and confirmed D1: **admins and partners**. Other tasks **Not built**.

| Task | Status | Evidence (2026-11-22, real stores, no paid API) |
|---|---|---|
| F30-T12 | Implemented | `POST /v1/index` removed from RAG (`services/rag/app/api/router.py`, schema `IndexRequest` deleted) → `test_rag_api.py::test_direct_index_route_is_gone`; `DELETE /v1/documents/{id}`: 403 for startup workspaces, 409 for `fund_policy` documents → `test_document_protection_db.py` (svc_rag under RLS, 7 cases); reserved type `DocType.FUND_POLICY` + `assignable_doc_type` (ingestion classifier output can never be a policy) → `shared/tests/test_reserved_doc_types.py`, `services/ingestion/tests/unit/test_reserved_doc_type.py`; canary positive control now goes through the only remaining path (presign → object store → ingestion confirm → Kafka → RAG consumer guard) → `shared/testing_ingest.py`, memo suite 60 passed; metric `vcos_rag_deletes_refused_total{reason}` |
| F30-T14 | Implemented | migrations `4e8a1c7b9d32` (ingestion: versions, successor index, lock trigger) and `6b2d9e4f1a73` (rag: `superseded_at`, lock trigger); `test_document_versions_e2e.py` (real API + Postgres + S3 + Kafka: stored original not overwritable, v2 added and v1 untouched, 409 on an old version, 404 on another tenant's document, 409 on a fund policy, duplicate creates no version, list/history metadata only, DB refuses update/delete from the service role) — ingestion 117 passed; `test_document_versions_db.py` (real Postgres + Qdrant: v1 superseded but kept, retrieval returns only v2, chunk lock, eraser still deletes) — rag 109 passed; `shared/tests/test_document_protection_db.py` (triggers enabled, locked columns exist) 2 passed; `document-list.test.tsx` 4 tests (Vitest 51 passed); browser `documents.spec.ts` new-version flow on the real stack (Playwright 22 passed); full strict regression 2026-11-23: **1048 passed, 0 failed, 0 skipped, 27 paused**; Docker Compose stack migrated (both triggers present) → SMOKE PASSED. Found while testing: (1) the new-version panel closed itself and hid the outcome → kept open, rows keyed by document family; (2) the e2e marker `Date.now()` sometimes passes the card-number checksum, so the test document was (correctly) quarantined → non-numeric marker |
| F30-T01 | Implemented (evidence note) | code read recorded above (2026-11-23) |
| F30-T13 | Implemented | retention job skips `fund_policy` documents and every startup workspace (`services/ingestion/app/core/retention.py`) → `test_retention_db.py::test_policies_and_startup_workspaces_are_never_deleted_by_retention` (real S3, Kafka, Postgres); ingestion suite 114 passed; `PUT /v1/tenant/settings` refuses a retention period for startup workspaces (403, nothing saved or announced) → `test_admin_console_e2e.py::test_startup_workspace_cannot_set_a_retention_period` (real Keycloak + Postgres), IAM 83 passed; settings page shows the retention rule instead of the input for startup workspaces and never sends a period → `settings-startup.test.tsx` (Vitest 47 passed) |

UI verification (`tools/ci/ui_e2e.ps1`), 2026-11-23: type-check, Vitest 47 passed, production build, **Playwright 21 passed**; Docker Compose stack rebuilt (rag, ingestion, iam) → `compose_smoke.py` **SMOKE PASSED**.

Full strict regression (paid APIs paused), 2026-11-23: **1041 passed, 0 failed, 0 skipped, 27 paused**. The first pass had 2 failures: screening could not reach the test Postgres from its container ("Network is unreachable", port 55432), and the RAG Kafka round trip timed out after the same kind of database read failure. Neither was a code failure. `-Resume` reran only those two suites (rag 107 passed, screening 34 passed) and reused the 12 suites that had passed with unchanged code.

Note: two RAG-suite runs today failed one consumer test with outcome `retry`. The owner attributed this to the laptop hibernating mid-run; it did not reproduce in 4 later runs. `tools/ci/run_tests.py --resume` (and `run_tests_docker.ps1 -Resume`) now continues an interrupted run from the suites that had not yet passed.

**F30-T01 evidence (code read 2026-11-23)** — design assumptions checked against the code:
- Owner service: **screening** owns `startups`, `score_results`, `scorecard_templates` (`services/screening/app/models/`) — no policy tables yet; it is the natural owner (fund thesis/scorecards). Its router has **no** `deny_startup_sandbox` guard today (approval, portfolio, risk, IAM admin routes have it); the policy routes must add it. Screening has **no Kafka consumer** yet — activation needs one (pattern: `services/approval/app/main.py`).
- Explanation path: `services/screening/app/core/explanation_service.py` → `llm.for_purpose("screening.explanation")`, called from `screening_service.py` step 6; the score is computed before it (policy text must not change the score, NR-10).
- Memo sections: `services/memo/app/core/section_writer.py` `SECTION_PROMPTS` (a `policy_fit` section is added there).
- Agent tools: static list `services/agent-runtime/app/core/tool_registry.py` `_TOOLS` (read-only tool added there).
- Classifier labels: `shared/documents/types.py` `DocType.FUND_POLICY`, `RESERVED_DOC_TYPES`, `assignable_doc_type` (classifier can never assign it) — exists since T12/T14.
- Approval: `SYSTEM_ONLY_ACTIONS` in `services/approval/app/api/queue.py` (users cannot create such items); there is **no four-eyes check** today (no decided_by ≠ requested_by test anywhere) — T05 adds it for `activate_fund_policy`.

| ID | Task | Requirements | Tests / proof | Depends |
|---|---|---|---|---|
| F30-T01 | Verify owner service, scorecard explanation path, memo sections, agent tool registry, classifier labels | PR-01…03 | evidence note | — |
| F30-T02 | Data model + migration (RLS, check constraints) + state machine | NR-02, NR-14 | state + RLS tests | T01 |
| F30-T03 | Policy API (create, upload version, scope, submit, suspend via new version; no delete/retire route) with roles | NR-01, NR-02 | API tests (403 for analyst/viewer/sandbox/platform) | T02 |
| F30-T04 | Ingestion policy route; reserved `fund_policy` doc type; F02 scans → flags | NR-06, NR-12 | ingestion tests incl. startup doc posing as policy | T03 |
| F30-T05 | Approval: `activate_fund_policy` system-only item, four-eyes check, activation consumer (new version supersedes the previous one) | NR-03, NR-04 | approval + Kafka tests | T03 |
| F30-T06 | RAG: index policy chunks with scope payload; superseded versions excluded from retrieval (kept); policy-clause retrieval; exclusion from evidence retrieval | NR-05, NR-07 | real Qdrant tests per scope | T05 |
| F30-T07 | Prompt assembly + gateway task `policy_fit` (catalog floor), grounding with clause citations | NR-08, NR-09, NR-15 | prompt + grounding tests; paid quality run before deployment | T06, F19 |
| F30-T08 | Consumers: screening explanation (score unchanged), memo `policy_fit` section, agent tool `fund_policy_clauses`; record versions used | NR-07, NR-10, NR-11 | service tests | T07 |
| F30-T09 | Adversarial suite: injection in policy, web/tool content, cross-tenant, prompt override attempts | NR-12, NR-13 | 0 policy/prompt changes, 0 cross-tenant reads | T08 |
| F30-T10 | UI: Fund policies settings page, approval card, policy-applied badges, policy-fit section | NR-01, NR-11 | Vitest + Playwright on the real stack | T03–T08 |
| F30-T11 | Metrics, audit, alerts, Grafana | NR-16 | promtool + real Prometheus | T05–T08 |
| F30-T12 | Close RAG gaps: startup-tenant guard on RAG write routes; `DELETE /documents` refuses policy documents and startup tenants; `POST /index` system-only (ingestion with F02 scans is the only path) | NR-20, NR-22, NR-23 | API tests per tenant class; scans always run | T01 |
| F30-T13 | Retention exemption for policy documents; startup tenants cannot set data-deleting settings | NR-20, NR-22 | retention + settings tests | T02 |
| F30-T14 | Startup document versioning: add-only, immutable once used in an evaluation | NR-21 | sandbox tests | T02 |
| F30-T15 | Platform-wide policies: platform API (platform admins), four-eyes approval, retrieval alongside tenant policies | NR-17, NR-18 | platform tests; 403 for tenant content | T05, T06 |
| F30-T16 | Route-inventory tests: no delete/retire route for policies; per tenant class the allowed write routes; no API for guardrails/evals/harness/prompts | NR-19, NR-22, NR-24 | inventory test over every service's routes | T03–T15 |
