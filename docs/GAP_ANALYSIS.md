# VC-OS — Documentation vs. Source Code Gap Analysis

**Date:** 2026-07-13
**Method:** Static audit of every service under `services/` (13 services), `shared/`, `frontend/`, `infrastructure/`, and `tests/`, cross-referenced against every claim in `docs/AWS_DEPLOYMENT.md` and `docs/CUSTOMER_PRESENTATION.md`. No code was modified. This document is the evidence base for the [Solution Architecture](SOLUTION_ARCHITECTURE.md) and test suite documents that follow.

**Headline finding:** The codebase is a genuinely-implemented, well-tested (~470+ test functions), 13-service FastAPI monorepo running on **Kafka + Qdrant + Neo4j + Keycloak + a bespoke workflow engine + direct Anthropic API/Ollama** — a fully self-hosted, Docker-Compose-based architecture. `docs/AWS_DEPLOYMENT.md` describes a *different, unbuilt* target system (Lambda, Aurora+pgvector, Cognito, EventBridge, Neptune, Bedrock, Step Functions, Terraform); **none of that code exists**. `docs/CUSTOMER_PRESENTATION.md` is largely accurate about the VC-firm feature set but overstates completeness on several specific claims, and its own "gap scorecard" (Slide 12) is trustworthy for the startup tier but silent on several implementation-quality gaps found below.

---

## A. Infrastructure & Deployment — `AWS_DEPLOYMENT.md` is 100% aspirational

| # | Doc claim | Actual code state | Evidence |
|---|---|---|---|
| A1 | `infrastructure/terraform/` "already aligns" with target module layout | Directory does not exist. `infrastructure/` contains only `docker/{loki,otel,postgres,prometheus}/` and `keycloak/realm-export.json` | Full directory listing |
| A2 | `shared/aws/{bedrock_client,cognito_verifier,eventbridge_publisher,s3_tenant_storage,secrets}.py` | None exist. `shared/` = `auth/`, `db/`, `events/`, `llm/`, `models/`, `utils/`, `tests/` only | Full directory listing |
| A3 | `shared/adapters/lambda_handler.py` + per-service `lambda_handler.py`, Mangum wrapper | Zero matches for `mangum` or `lambda_handler` anywhere under `services/*/app/` | grep across all services |
| A4 | Compute: Lambda (10 svcs) + Fargate Spot (3) + Step Functions | Compute: Docker containers, one `Dockerfile` per service, Uvicorn/FastAPI, run via `docker-compose.yml` | `docker-compose.yml`, `services/*/Dockerfile` (13 confirmed) |
| A5 | Identity: two Cognito user pools (`vc-os-firms`, `vc-os-startups`), JWT branching on pool claim | One Keycloak realm (`infrastructure/keycloak/realm-export.json`). `shared/auth/middleware.py` fetches JWKS from Keycloak's `/protocol/openid-connect/certs`, decodes via `python-jose`. No pool-branching logic; no second identity boundary | `shared/auth/middleware.py:12-35` |
| A6 | Event bus: EventBridge (`vc-os-events`) replacing Kafka | `shared/events/producer.py` wraps `kafka-python`'s `KafkaProducer`; `topics.py` defines 7 real Kafka topics. No EventBridge SDK usage anywhere | `shared/events/producer.py`, `topics.py` |
| A7 | DB: Aurora Serverless v2, 13 schemas, `pgvector`, RLS via `SET LOCAL app.current_tenant` | Single Postgres 16 container, one schema. Vector store is **Qdrant** (`qdrant-client`), not pgvector. `shared/db/session.py` (35 lines) is a bare async engine/sessionmaker — **no tenant-context or RLS logic at all** | `docker-compose.infra.yml`, `services/rag/app/core/qdrant_store.py`, `shared/db/session.py` |
| A8 | Graph DB: Neptune Serverless | Neo4j 5.20 (`neo4j` driver, real Cypher MERGE/MATCH) | `services/entity/app/core/graph_builder.py:12`, `docker-compose.infra.yml` |
| A9 | LLM: Bedrock (Claude via boto3, Titan embeddings) | Direct `anthropic` SDK (Sonnet/Opus) for analysis/complex tasks + local Ollama (`llama3.2`, `nomic-embed-text`) for extraction/embeddings. Tested and matches doc'd router logic almost exactly — just a different provider | `shared/llm/client.py`, `shared/tests/test_llm_router.py` |
| A10 | Agent-runtime orchestration: AWS Step Functions | Bespoke custom async engine (`core/workflow_engine.py`) dispatching via plain `httpx.AsyncClient` calls between services. **Not** Step Functions, and **not** Temporal either — despite a Temporal container running in `docker-compose.infra.yml`, zero Temporal SDK imports exist anywhere in `agent-runtime`. The Temporal container is provisioned but unused ("dead infra") | grep for `temporal`/`stepfunctions`/`boto3` in `services/agent-runtime` = 0 hits |
| A11 | Tenant isolation: Postgres RLS policies (`CREATE POLICY ... USING (tenant_id = current_setting(...))`) | ~~Zero matches for RLS … isolation only at the application layer~~ **Updated 2026-11-15 (F01): RLS enabled + FORCED with policy `tenant_isolation` on all 31 tenant tables; every API route and both Kafka consumers use transaction-bound tenant sessions; services connect as least-privilege `svc_<service>` roles and refuse to start as superuser/BYPASSRLS.** Application filters remain as defence in depth. Still differs from the AWS doc: single Postgres 16 (not Aurora), tenant bound via `set_config(…, true)` from a SQLAlchemy `after_begin` hook (not a per-request `SET LOCAL` string). See row A11a for evidence and limits. | was: repo-wide grep 2026-11-14 |
| A11a | Evidence for A11 (2026-11-15) | `shared/db/rls.py`, 13 `services/*/alembic/versions/20261115_*_tenant_rls.py`, `shared/db/session.py` (`TenantSession`, `get_tenant_db`, `tenant_session`), `shared/db/roles.py` + `provision.py` + `role_check.py`, `shared/events/consumer.py`, `services/iam/app/core/erasure.py`. Runs: `tools/db/verify_migrations.ps1` 10/10 PASS; `tools/ci/run_tests.py --strict` → **lint ok, 688 passed, 0 failed, 0 skipped** (real Postgres 16, Kafka 3.8, Qdrant 1.9.4, Neo4j 5.20, Redis 7). *(Note 2026-11-19: Qdrant is now v1.20.0 — 1.9.4 cannot serve the `query_points` API of qdrant-client 1.20; see section G.)* Catalog-driven RLS suite over every tenant table (mutation-checked); 200-operation two-tenant concurrency test on a 3-connection pool (mutation-checked); TC-SEC-01…09 covered (TC-SEC-10 belongs to F06 quotas). **Limits:** the CI workflow `.github/workflows/ci.yml` has not run on GitHub (project not in a repository yet); the full `docker compose` stack has not been started end to end (F17); Keycloak/Temporal/Langfuse containers still use the Postgres superuser; no startup Keycloak client exists, so sandbox tenants cannot sign in until F04 adds it. | `specs/features/F01-tenant-isolation/tasks.md` EVAL records |

**Implication:** Section 15 of `AWS_DEPLOYMENT.md` ("Migration Plan — Week 1 through Week 7") assumes existing Terraform and partial AWS wiring to build on. In reality, Week 1 must start from zero: no IaC, no AWS SDK usage, no cloud-native identity, no cloud-native event bus, no cloud-native vector/graph store. Treat the whole document as a **target-state proposal**, not a partially-completed migration.

---

## B. Startup Self-Service Tier — confirmed absent (matches doc's own admission, with more detail)

| # | Gap | Evidence |
|---|---|---|
| B1 | No `startups.vc-os.io` frontend. The single Next.js app (`frontend/src/app/`) has routes `dashboard/`, `memos/[id]/`, `portfolio/`, `approvals/`, `settings/`, `startups/[id]/` — all VC-firm-oriented. `startups/page.tsx` renders a "Deal Pipeline" CRM table (score, sector, stage, recommendation), not a founder-facing upload/feedback flow. Zero deck-upload, scorecard-for-founders, or anonymous-intake routes exist | `frontend/src/app/**` listing |
| B2 | Frontend auth is `keycloak-js` directly (no `next-auth` package or references found anywhere, despite `docker-compose.yml` defining `NEXTAUTH_URL`/`NEXTAUTH_SECRET` env vars for the frontend container — dead config) | `frontend/package.json`, grep for `next-auth` |
| B3 | No `user_type`/pool-branching logic anywhere; no `startup-sandbox:<id>` tenant namespace pattern; no RAG exclusion filter for VC-firm queries | grep across `shared/`, `services/rag/`, `services/iam/` |
| B4 | No "improvement memo" template — zero matches for "improvement" in `services/memo/**/*.py` (doc's own text admits this needs "a second prompt template") | `services/memo/app/**` |
| B4 update 2026-11-24 | *Corrected:* an improvement memo now exists (F05, **Partial**): `services/memo/app/core/improvement.py`, `POST/GET /v1/improvement-memos`, `/startup/feedback`. It is refused today because no model meets the measured quality floor (Sonnet 5.5/4.6 0.778 < 0.80; `evals/model_quality/improvement_memo-2026-11-24.json`) | `specs/features/F05-improvement-memo/tasks.md` |
| B5 | No Stripe integration, no quota-enforcement code anywhere | grep for `stripe`, `quota` |
| B5 update 2026-11-26 | *Corrected:* F06 (**Partial**) adds the founder review quota (rolling 30 days, enforced in IAM before any model call), Stripe TEST checkout and a signed, idempotent webhook, and the `/startup/plan` page. Open: the owner's Stripe test key for a real checkout/webhook run, and Pro/Launch limits | `specs/features/F06-quota-billing/tasks.md` |
| B1–B3 update 2026-11-23 | *Corrected:* B1–B3 are no longer accurate. F04 added the founder route group `frontend/src/app/startup/*` (same Next.js app, owner decision), the Keycloak client `vc-os-startup` with self-registration, and `startup-sandbox:<id>` workspaces created at onboarding (`services/iam/app/api/startup.py`). Sandbox exclusion from VC queries is enforced by tenancy (F01). See section K | `specs/features/F04-startup-identity-frontend/tasks.md` |
| B6 | No fundability-trajectory feature — blocked by Gap D9 below (eval service doesn't track deal outcomes at all, so there is no score history to chart) | `services/eval/app/models/**` |

---

## C. Roadmap features the doc itself marks unbuilt — confirmed genuinely absent

All verified as **zero references anywhere in the codebase**: Practice-Mode AI Q&A Simulator, Warm-Intro Matcher, comparable-funded-companies data seed / public-deck corpus ETL, dedicated founder-background-check connectors (LinkedIn/Pipl/public records), deal-room shareable-link export (2026-11-23: withdrawn; replaced by founder file export, F24 v0.2; warm-intro matcher re-scoped to public-data investor-fit, F14 v0.2), investor-CRM-lite for founders, LP reporting-pack generator. `services/risk/app/core/adverse_event_detector.py` does generic web search + LLM classification when a `search_client` is explicitly injected — it is not a dedicated background-check integration, but it's the closest existing building block for that feature.

---

## D. Claimed "✅ Implemented" in `CUSTOMER_PRESENTATION.md` but materially incomplete or mismatched

This is the most actionable category — these are features marketed as done that need real follow-up work, not net-new builds.

| # | Feature | Doc claim | What's actually true |
|---|---|---|---|
| D1 | Ingestion connectors | "Drag-drop or email-forward any format... parses, classifies, indexes automatically" incl. screenshots | Connectors are DB records only (`type` is a free-text field) — **no actual Gmail/IMAP/Google Drive API client code exists**; triggering a connector just creates a job row. **Screenshot/image parsing has zero implementation** (no OCR library, no image parser file). URL ingestion has no dedicated fetcher beyond generic HTML parsing |
| D2 | Memo "approval workflow" | Listed as implemented alongside memo generation | `services/memo/app/api/router.py` has generate/get/update-section/export/list endpoints only — **no approve/reject/status-transition endpoint anywhere**. Export only supports `format=json`; other formats return `400`. **Update 2026-11-22 (F07):** submit endpoint, lifecycle `draft → pending_approval → approved` with version lock and new draft, decisions through the approval queue via `vc.approval.requested` / `vc.approval.decided`, Markdown and PDF export with citations and a workspace footer — status and evidence in `specs/features/F07-memo-approval-export/tasks.md` |
| D3 | Approval "audit trail... exact documents that informed it" | LP-ready audit trail with document linkage | `Decision` model has `comment` (free text) and `context_json` (blob) — **no `document_ids`/citation field**. The specific-document linkage claim is not enforced by schema |
| D4 | Approval "DynamoDB Streams for notifications" | Real-time notification pipeline | `notification_service.py` literally docstrings itself: *"Placeholder notification service. Real implementation would dispatch via email, Slack, or a message bus."* It only calls `logger.info`. No AWS SDK usage anywhere in the service |
| D5 | Agent-runtime "human checkpoints" | Multi-step workflows "with human checkpoints where you want them" | No `pending_approval`/pause-resume state found in `workflow_engine.py`. Workflows run to completion or failure; there is no pause/resume-on-approval mechanism |
| D6 | Financial "flags anomalies vs. stage benchmarks" | Benchmarked against real funded-company data | `anomaly_detector.py` uses **hardcoded class constants** (`RUNWAY_CRITICAL_MONTHS=6`, `BURN_SPIKE_THRESHOLD=0.25`, etc.) — no stage/sector benchmark dataset exists anywhere |
| D7 | Market-intel "GitHub stars, HN discussions, LinkedIn signals" | Multi-source signal synthesis | Only generic Tavily text-search queries (e.g. `"{sector} market trends funding 2024"`). No GitHub/HN/LinkedIn API integration. Market-size/saturation are heuristics based on competitor count, not real TAM data |
| D8 | Risk "continuously scans" | Ongoing monitoring | One-shot, API-triggered analysis only — no scheduler, cron, or background worker of any kind |
| D9 | Eval "logs actual outcome (closed/passed/performed/died)... learns which signals predict returns" | Outcome-driven rubric improvement | **The service that exists is a RAG-quality evaluator** (RAGAS-style precision/recall/faithfulness/hallucination scoring, cost/latency tracking) — this is a genuinely good, well-tested (44 unit + 10 integration tests) feature, but it is **not the feature described**. There is no deal/outcome model, no signal-correlation logic, no A/B scoring anywhere. This is the single largest claim-vs-code mismatch in the document — the label is reused for a different capability |
| D10 | Entity graph runs on "Neptune" | — | Runs on Neo4j. Naming-only mismatch; functionally sound |
| D11 | RAG runs on "pgvector" | — | Runs on Qdrant. Naming-only mismatch; functionally sound |

---

## E. What's genuinely solid (do not re-scope these)

- **Screening, Ingestion parsers, Entity NER/canonicalization/graph, RAG hybrid retrieval (dense+BM25+RRF+reranker+citations), Memo section generation + citation builder, Risk analyzer orchestration, Portfolio health scoring + alerting, IAM RBAC/ABAC/audit logging, Eval RAG-quality scoring** are real, non-trivial, LLM- or algorithm-backed implementations with matching test coverage. No `TODO`/`FIXME`/`NotImplementedError`/stub markers were found in any of these services' production code.
- Agent-runtime's 4 real cross-service workflows (`startup_intake`, `full_diligence`, `portfolio_health`, `market_scan`) genuinely orchestrate other services over HTTP with execution tracing — the "AI analyst team" pitch is directionally true even though the transport (`httpx`, not Step Functions/Temporal) differs from both docs.

---

## G. AI guardrails (F02) — status 2026-11-19

Source of truth: `specs/features/F02-ai-guardrails/tasks.md` (task rows + EVAL records) and `design.md` §4–4d. Status words: Implemented = code + passing test; Partial = code with a documented gap.

| Task | Status | What exists (evidence) | Gap |
|---|---|---|---|
| T01 call-site inventory | Implemented | `design.md` §7 | — |
| T02 adversarial + quality set | Partial | injection corpus `shared/tests/guard_corpus.py` (22 attacks / 20 benign); per-model quality `tools/eval/model_quality.py` (ner, compliance, scoring); grounding golden set `evals/golden/grounding-v1.json` (46) | adversarial set for every purpose (memo, risk contract, market web content, …); golden labels need human review |
| T03 guard chokepoint | Implemented | `shared/llm/guard/*`, `shared/tests/test_guarded_llm.py` | — |
| T04 all call sites migrated + bypass check | Implemented | 20 sites, `shared/tests/test_no_model_bypass.py` 0 findings | CI does not run live tests yet |
| T05 C4 quarantine at ingestion | Partial | quarantine, admin review, masked release; real Postgres/Kafka/S3-compatible e2e | email/Slack delivery; real AWS S3 (UI built 2026-11-19) |
| T06 injection + hidden text | Partial | parser hidden-text hook (PDF render contrast, DOCX, PPTX, HTML/email, XLSX flagged-but-kept), review routing, alert; UI 2026-11-19 | CI run on GitHub (T11) |
| T07 schema validation, retry, fail closed | Implemented | `test_failure_path_*` / `test_invalid_*` across services | — |
| T08 tenant check + leakage (canaries) | Implemented | live two-tenant canary suite `services/memo/tests/integration/test_tenant_canary_e2e.py` (real Keycloak, rag, memo, financial, Claude) | output-side leakage scan proven by unit tests only |
| T09 grounding | Partial | Markdown-aware claim units, number rule, two-model citation agreement (sonnet-5-5 + haiku-5-5), golden set 0 violations | **live NR-05 = 0 not met**: 2 of 76 citations disputed by an independent judge (2.6%), 2 of 171 claims unlabelled (1.2%) (UI built 2026-11-19) |
| T10 agent guard | Partial | allow-lists, token forwarding, privileged-action block, real Keycloak e2e | pause-for-approval (actions are blocked, not paused); UI built 2026-11-19 |
| T11 eval gate in CI | Partial | `tools/eval/eval_gate.py`, thresholds `evals/thresholds.json` (proposed, SYS-D-03); full gate run: 5 of 6 checks pass | `grounding_live` fails (threshold 0, owner decision); workflows not run on GitHub (no repository/secrets); `ci.yml` predates live tests |
| T12 this update | Implemented (documentation) | this section | — |

Last full strict run (live providers, all stores, e2e stack): **911 passed, 0 failed, 0 skipped** (2026-11-19). Not re-run after the two-model-agreement change (API credit exhausted). Alerts: 12 Prometheus rules, promtool tests pass; 8 verified firing in a real Prometheus + Grafana. Defects found by these suites and fixed on 2026-11-19 include: RAG dense retrieval broken against qdrant-client 1.20 (server upgraded to v1.20.0), Kafka consumer threads sharing the app's DB/Redis/Qdrant clients across event loops, the embedding cache bypassing the guard, and the embedding path not checking foreign canaries.

## H. Model gateway and routing (F19) — status 2026-11-20

Source of truth: `specs/features/F19-model-gateway-routing/tasks.md`. Summary:

- **Implemented:** catalog with verified prices and measured quality (T02); routing policy, deny by default (T03); gateway with content-free audit and OTel spans (T04); every service call through the gateway (T05); embeddings via the gateway with a re-index guard (T07).
- **Partial:** id/price verification (T01), key handling (T06, no BYOK; scan covers the working tree only), CI checks (T09, Anthropic id check paused), measured quality for only 4 task types (T11), budget downgrade (T12), token budgets / batch / live cache proof (T13), and the per-tenant weekly cost report T14 (built in every layer and tested with real Postgres, Kafka, Ollama, Keycloak and Prometheus, but no real paid-API call has gone through it yet).
- **Not built:** LangChain adapters (T08, needs F20).

Full strict run 2026-11-20 (paid APIs paused, all stores, e2e stack): **941 passed, 0 failed, 0 skipped, 26 paused**. UI: Vitest 26 passed; Playwright 12 passed on the real stack (one earlier run of the UI script failed; the failing test was not captured; 4 later runs passed). The previous line in §G ("911 passed … 0 skipped", live) predates the gateway.

Environment note 2026-11-20: after a restart Windows reserved TCP 56275–56374, so the Qdrant test port moved from 56333 to 58333 (`tools/ci/test_stores.ps1`, `run_tests_docker.ps1`, `agent_e2e_stack.ps1`, `frontend/e2e/documents.spec.ts`).

## I. Administration console (F29) — status 2026-11-20

Source of truth: `specs/features/F29-admin-console/tasks.md`. **Partial.** Built and tested on the real stack (Keycloak, Postgres/RLS, Kafka, Prometheus): tenant registry and tenant creation (platform admins), suspension, tenant user management through the Keycloak Admin REST API, versioned tenant settings with the AI policy applied by the model gateway, in-app notifications (approval items, quarantine, budget alerts), monthly budget soft alerts, platform cost report with CSV, consoles in the UI. Retention (documents and everything derived from them, hourly) and the web-research switch are enforced since 2026-11-20 (F29-T13/T14). Open: e-mail notifications (owner decision D4: later, needs SMTP/SES); the Keycloak admin client secret for non-local environments (owner). Memo citations of deleted documents are marked as such (citations created before 2026-11-20 cannot be).

Full strict run 2026-11-20 after F29 incl. retention and web-research enforcement: **983 passed, 0 failed, 0 skipped, 27 paused** (paid APIs); UI: Vitest 35 passed, Playwright 19 passed on the real stack. A RAG Kafka test was fixed on the way (it assumed it was the only consumer of its topic and replayed the topic from the start).

## J. Local Docker stack (F17) — status 2026-11-21

Source of truth: `specs/features/F17-local-docker-verification/tasks.md`. **Partial.** The full Compose stack was run for the first time: 15 images build, 20 containers healthy, `tools/ci/compose_smoke.py` passed (Keycloak sign-in, upload to a local S3-compatible store, ingestion → Kafka → RAG indexing with local embeddings), browser sign-in lands on the Pipeline page. The run found and fixed 11 defects, among them health checks that could never pass (`curl` missing in the images), Kafka not starting (two listeners on one port), no local object store, and **Kafka consumers that stopped for good when the broker was down at service start** (now retry, metric + alert). Idle memory ≈4.3 GiB. Host Kafka port is now 29092.

## K. Startup identity and founder app (F04) — status 2026-11-23

Source of truth: `specs/features/F04-startup-identity-frontend/tasks.md`. **Partial.** Built and tested on real Keycloak, Mailpit (local SMTP), Postgres/RLS and the stores: founder self-registration on the separate client `vc-os-startup` with e-mail verification; workspace-less accounts refused everywhere except onboarding; onboarding creates `startup-sandbox:<id>` with the founder as admin, records consent and is rate-limited; uploads in startup workspaces need current consent and are limited to PDF/PPTX/DOCX/XLSX ≤ 25 MB; workspace deletion erases every store, removes the accounts and sends a confirmation e-mail; founder pages under `/startup`; a check that no mock sign-in ships. Also run by hand on the compose stack in a browser. Bugs found on the way: a realm-file placeholder syntax that silently fell back to its default, `kc.sh import --override` not resolving placeholders, compose IAM missing object-store settings (erasure could never complete), and a header role badge showing `default-roles-vc-os`. **Open:** plan tier into model routing (F06), terms-of-use text awaiting owner approval (`frontend/src/content/legal.ts`), AV-scanning decision.

Full strict run 2026-11-23 after F04: **1062 passed, 0 failed, 0 skipped, 27 paused** (paid APIs). The first attempt had 8 failures — tests not updated for F04 (tenant-table counts 40 → 42 in the erasure test; the consent query sat in `shared/`, outside the cross-service-SQL scan, and moved to `services/ingestion/app/core/consent.py`); a RAG test then lost its Qdrant connection after the laptop suspended and passed on `-Resume`. UI: type-check and production build passed; Vitest 61 passed; Playwright 24 of 25 passed in the full run — the memo-approval test timed out at 240 s *after* the approval had been applied (service logs: decision applied 17:42:36), because each page round trip on the `next dev` server took about 70 s; it passed on rerun (2 passed, 4.5 min). That test is close to its time limit on this machine.

Later on 2026-11-23, preparing `docs/deployment/LOCAL_TESTING_GUIDE.md` on the compose stack found two gaps, now fixed: (1) workspaces that exist only in Keycloak (the realm's seeded firms) were missing from the platform registry — new `POST /v1/platform/tenants/sync` + *Find existing tenants* (F29-T15); (2) the VC sign-in page offered "Register", and a workspace-less account saw an empty failing VC app — login theme `infrastructure/keycloak/themes/vcos` (registration only on the founder client) + an explanation page in the VC app (F04-T11). Tests: IAM suite 99 passed; Vitest 66 passed; Playwright 27 passed (`./tools/ci/ui_e2e.ps1` → UI VERIFICATION PASSED). Compose stack updated (theme switched with `kcadm`, users kept) and checked in a browser: no "Register" on the VC sign-in page.

## F. Test coverage gaps

| # | Gap | Evidence |
|---|---|---|
| E1 | `tests/e2e/` is an empty placeholder — only `__init__.py`, zero test files, despite a `make test-e2e` target and `playwright`+`k6` in `requirements-dev.txt` | Directory listing |
| E2 | `services/agent-runtime/tests/integration/` contains only `__init__.py` — 0 integration tests for the service that ties every other service together | Directory listing |
| E3 | ~~No tests exercise cross-tenant isolation at the database level~~ **Resolved 2026-11-15 (F01):** database-level isolation tests now exist and pass — `shared/tests/test_rls_isolation.py` (every tenant table, non-superuser role, no app filter), `test_db_roles.py`, per-service `*_db.py` suites, `services/portfolio/tests/integration/test_concurrency_isolation.py`, `services/iam/tests/integration/test_tenant_erasure.py`. They need `VCOS_TEST_DATABASE_URL` (and Kafka/Qdrant/Neo4j/Redis URLs) and skip without them; `tools/ci/run_tests.py --strict` fails on any skip. | Follows from Gap A11 / A11a |
| E4 | No tests validate any AWS-migration code path (impossible — no such code exists) | Follows from Section A |

Per-service test counts (unit + integration, confirmed non-trivial/real by the audit, not skeleton files):

| Service | Approx. test functions | Notes |
|---|---|---|
| ingestion | ~49 | parsers ×4 formats, metadata extractor, deduplicator, API |
| entity | ~26 | canonicalizer, confidence scorer, NER, API |
| rag | ~55 | chunkers, citation builder, embedder, retriever, API |
| screening | ~20+ | rules engine, scorecard engine, signal extractor, API |
| market-intel | ~17 | competitor extractor, trend summarizer, peer comparator, API |
| financial | ~41 | parser, KPI extractor, anomaly detector, scenario analyzer, API (largest of the "5") |
| memo | ~17 | template manager, section writer, citation builder, API |
| risk | ~24 | contract, compliance, cap table, red-flag, API |
| portfolio | 18 | 15 unit + 3 integration |
| approval | 16 | 13 unit + 3 integration |
| agent-runtime | 31 | 31 unit + **0 integration** |
| iam | 50 | 40 unit + 10 integration (best-covered of the "5") |
| eval | 54 | 44 unit + 10 integration (best-covered overall, but for RAG-quality not deal-outcome) |
| shared | 6 | LLM router only |
| tests/integration (top-level, cross-service) | 96 | 3 phase files, 561/756/676 lines |
| tests/e2e | 0 | empty |

**Total: ~470+ real test functions.** This is a well-tested codebase for the features it actually has — the gap is entirely about *scope claims*, not *code quality*.

*Update 2026-11-19 (later): the frontend can now reach the services (Keycloak sign-in, bearer tokens, per-service proxy) and the F02 pages are built; browser tests on the real stack: 10 passed (`specs/features/F02-ai-guardrails/tasks.md` EVAL-F02-UI).*
