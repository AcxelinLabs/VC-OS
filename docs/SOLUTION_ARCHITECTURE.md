# VC-OS — Solution Architecture Document

**Date:** 2026-07-13
**Status:** Reflects verified current-state code (2026-07-13 audit) plus a scoped plan to close the gaps documented in [GAP_ANALYSIS.md](GAP_ANALYSIS.md). Supersedes no prior architecture doc — `AWS_DEPLOYMENT.md` and `CUSTOMER_PRESENTATION.md` remain as target-state / marketing references; this document reconciles them with reality and defines what to build next.

---

## 1. Purpose & Scope

VC-OS is a 13-service platform that takes a venture deal from raw inbound document to investment-committee decision, then monitors the resulting portfolio company. This document describes:

1. The **as-built architecture** (verified against source, not docs).
2. The **gap-closure architecture** — the minimum set of changes needed so the codebase matches what `CUSTOMER_PRESENTATION.md` already promises customers.
3. The **target cloud architecture** (`AWS_DEPLOYMENT.md`) treated explicitly as **Phase 2**, decoupled from Phase 1 gap-closure so the two efforts don't get conflated in planning.

Out of scope: pricing, sales process, and any UI visual design.

---

## 2. As-Built Architecture (verified 2026-07-13)

### 2.1 Deployment topology (current)

```
                        ┌─────────────────────────────┐
                        │   Next.js frontend (VC-firm  │
                        │   only) — keycloak-js auth   │
                        │   :3000                      │
                        └──────────────┬────────────────┘
                                       │ HTTP
        ┌──────────────────────────────┼──────────────────────────────┐
        │            13 FastAPI services, one container each          │
        │  iam(8001) eval(8002) ingestion(8003) entity(8004)          │
        │  rag(8005) screening(8006) market-intel(8007)               │
        │  financial(8008) memo(8009) portfolio(8010) risk(8011)      │
        │  approval(8012) agent-runtime(8013)                         │
        └───┬─────────┬─────────┬─────────┬─────────┬─────────┬───────┘
            │         │         │         │         │         │
       Postgres16  Kafka+ZK   Qdrant     Neo4j    Keycloak  Temporal
       (1 schema,  (7 topics, (vectors)  (graph)  (auth,    (container
        shared)     KRaft-    per        entity   1 realm)  running,
                    style)    tenant                        UNUSED by
                    events                                  code)
                                                    │
                                          Redis · Prometheus/Grafana/Loki
                                          · Langfuse · Ollama (local LLM)
                                          · Anthropic API (cloud LLM)
```

Every service: FastAPI + SQLAlchemy(async) + Alembic migrations + its own `Dockerfile`, unit tests (`tests/unit`) and integration tests (`tests/integration`) using `testcontainers`. Orchestrated locally via `docker-compose.yml` (`include: docker-compose.infra.yml`).

### 2.2 Cross-cutting concerns (current implementation)

| Concern | Current mechanism | File(s) |
|---|---|---|
| AuthN | Keycloak realm `vc-os`, RS256 JWT, JWKS fetched at `shared/auth/middleware.py` | `shared/auth/middleware.py` |
| AuthZ | Role-based (`require_roles()` dependency) + resource/action ABAC matrix in IAM (`admin/partner/analyst/viewer`) + a sensitivity gate | `services/iam/app/core/permissions.py` |
| Tenant isolation | **Application-layer only** — every query manually filters `.where(Model.tenant_id == user.tenant_id)`. No DB-level enforcement | repo-wide pattern |
| Event bus | Kafka, 7 topics (`vc.ingestion.raw`, `vc.entity.resolved`, `vc.startup.scored`, `vc.portfolio.alert`, `vc.approval.requested`, `vc.workflow.completed`, `vc.ingestion.deadletter`) | `shared/events/{producer,topics}.py` |
| LLM routing | `TaskType` enum → Ollama (`llama3.2`, extraction/classification/short-summarize) or Anthropic (`claude-sonnet-4-6` analysis/memo/risk/scoring, `claude-opus-4-6` complex-reasoning/IC-memo) | `shared/llm/client.py` |
| Vector search | Qdrant, per-collection, `tenant_id` required filter on every search/upsert/delete | `services/rag/app/core/qdrant_store.py` |
| Graph | Neo4j, tenant-scoped Cypher | `services/entity/app/core/graph_builder.py` |
| Workflow orchestration | Bespoke async engine (`Workflow` DB rows + handler dispatch), calls sibling services over `httpx`, execution tracing persisted per step | `services/agent-runtime/app/core/{workflow_engine,workflow_handlers,execution_tracer}.py` |
| Observability | OpenTelemetry Collector → Prometheus/Grafana + Loki; Langfuse for LLM traces | `infrastructure/docker/{otel,prometheus,loki}/` |

### 2.3 Service inventory & real capability summary

| Service | Real capability (verified) | Known scope gap (see [GAP_ANALYSIS.md](GAP_ANALYSIS.md)) |
|---|---|---|
| ingestion | Parses PDF/DOCX/XLSX/PPTX/HTML/TXT/EML/MSG/CSV; presigned upload; dedup | No live email/Drive connector; no screenshot/image (OCR) support |
| entity | LLM NER, 3-stage canonicalization, Neo4j graph writer, Kafka consumer | — |
| rag | Hybrid dense(Qdrant)+BM25+RRF+LLM reranker, citation builder | — |
| screening | Configurable weighted rubric engine, ranked pipeline | — |
| market-intel | Tavily search + LLM synthesis | No GitHub/HN/LinkedIn signals; TAM sizing is a heuristic |
| financial | KPI extraction, rule-based anomaly detection | Thresholds hardcoded, not real stage/sector benchmarks |
| memo | Section-by-section drafting, token-overlap citation matching | No approval workflow endpoint; no "improvement memo" mode; export is JSON-only |
| risk | Contract/compliance/cap-table/adverse-event orchestration | One-shot only, no continuous scanning; adverse-event search is generic, not a background-check integration |
| portfolio | Weighted health scoring, threshold+regex alerting | — |
| approval | Decision/ReviewItem models, override-rate analytics | Audit trail has no document linkage; notifications are a logging placeholder |
| agent-runtime | 4 real cross-service workflows via httpx, execution tracing | No human-checkpoint pause/resume; 0 integration tests |
| iam | Keycloak JWT verification, RBAC, ABAC, audit log | No Postgres RLS |
| eval | RAGAS-style RAG-quality scoring (precision/recall/faithfulness/hallucination), cost/latency tracking | **Not** a deal-outcome tracker — no outcome model exists at all |

---

## 3. Phase 1 — Gap-Closure Architecture (make the code match the current customer promise)

Goal: without changing cloud provider or infra strategy, close the **Category D** mismatches from `GAP_ANALYSIS.md` — the features already marketed as "✅ Implemented" — plus stand up the startup self-service tier that the presentation deck schedules as a 6-week build.

### 3.1 Design decisions

1. **Keep Keycloak, Kafka, Qdrant, Neo4j, Postgres, the bespoke agent-runtime engine.** They work, they're tested, and rewriting them onto AWS primitives is a separate, larger decision (Phase 2). Don't block customer-facing fixes on an infra migration.
2. **Add a second Keycloak realm (or a second client + `user_type` custom claim in the existing realm)** for startups, mirroring the two-pool design in `AWS_DEPLOYMENT.md` but on the identity provider already in production use. `shared/auth/middleware.py`'s `CurrentUser` gains a `user_type: Literal["vc_firm","startup"]` field.
3. **Namespace startup tenants** as `startup-sandbox:<id>` exactly as `AWS_DEPLOYMENT.md` §7 specifies — this part of the target design is provider-agnostic and should be implemented now, since RAG (Qdrant) and Postgres queries already filter by `tenant_id` string.
4. **New `frontend-startup/` Next.js app**, reusing the design system from `frontend/src/components/ui`, talking to the same backend services with reduced route access enforced server-side (not just hidden in the UI).

### 3.2 Component-level changes required

| Gap | Change | New/modified files (indicative) |
|---|---|---|
| D1 — connectors | Add real Gmail (OAuth + Gmail API) and Google Drive connector clients; add an image parser (Tesseract OCR or a vision-LLM call) for screenshot uploads | `services/ingestion/app/core/connectors/{gmail,gdrive}.py`, `app/core/parsers/image_parser.py` |
| D2 — memo approval | Add `POST /v1/memos/{id}/approve`, `/reject`, `status` field on the memo model, wire to `vc.approval.requested` Kafka topic | `services/memo/app/api/router.py`, `app/models/memo.py` |
| D3 — approval audit trail | Add `document_ids: list[UUID]` to `Decision`, populate from the source review item's context | `services/approval/app/models/decision.py` |
| D4 — approval notifications | Replace placeholder with real email (SES-equivalent/SMTP) + Slack webhook dispatch, triggered off `vc.approval.requested`/`vc.portfolio.alert` | `services/approval/app/core/notification_service.py` |
| D5 — human checkpoints | Add `pending_approval` workflow state + `SendTaskSuccess`-equivalent resume endpoint (`POST /v1/workflows/{id}/resume`) in agent-runtime | `services/agent-runtime/app/core/workflow_engine.py` |
| D6 — financial benchmarks | Replace hardcoded constants with a `stage_benchmarks` table seeded from public funded-company data, looked up by stage+sector | `services/financial/app/models/benchmark.py`, seed migration |
| D7 — market-intel signals | Add GitHub (stars/activity via REST API) and optionally an HN Algolia search integration; keep LinkedIn out of scope (ToS risk — flag as a legal decision, not an engineering one) | `services/market-intel/app/core/github_signal.py` |
| D8 — risk continuous scanning | Add an EventBridge/Kafka-triggered periodic re-scan (`ingestion-scheduler`-equivalent using Kafka + a cron producer), not just on-demand | `services/risk/app/core/scheduler.py` |
| D9 — eval outcome tracking | This is a **net-new capability**, not a fix — see 3.3 below | new models + endpoints |
| B1-B6 — startup tier | New frontend app, second identity boundary, sandbox tenant isolation, improvement-memo prompt, Stripe quota gate, fundability dashboard (depends on D9) | see 3.4 |

### 3.3 New: Deal-Outcome Tracking (closes D9, unblocks B6)

The existing `eval` service should keep its RAG-quality-scoring responsibility unchanged (it's solid) and gain a **new, separate model** rather than overloading its purpose:

- `eval.DealOutcome` — `startup_id`, `tenant_id`, `outcome ∈ {advanced, passed, ic_approved, ic_rejected, closed, dead}`, `outcome_date`, `screening_score_at_decision` (FK snapshot).
- `POST /v1/eval/outcomes` (written by the `approval` service on final decision, via Kafka consumer).
- `GET /v1/eval/signal-correlation` — correlates screening dimension scores against outcomes (start with a simple point-biserial/logistic-regression pass, not a full ML pipeline).
- This is the dependency that unblocks the "fundability score trajectory" dashboard promised to startups.

### 3.4 Startup Self-Service Tier — component diagram

```
startups.vc-os.io (new Next.js app)
        │
        ▼
Keycloak realm "vc-os", client "startup-app", custom claim user_type=startup
        │
        ▼
Existing API Gateway-equivalent (direct service calls, same as today — no gateway exists yet, see Phase 2)
        │
        ├─ ingestion  (upload deck)               tenant_id = startup-sandbox:<id>
        ├─ screening  (score deck)                 same
        ├─ memo       (NEW improvement-memo mode)  same
        ├─ eval       (NEW DealOutcome + fundability score history)
        └─ RAG query filter: VC-firm queries EXCLUDE tenant_id LIKE 'startup-sandbox:%'
```

Effort estimate mirrors `CUSTOMER_PRESENTATION.md` Slide 13 (6 weeks) and is realistic given the audit — most backend services need additive changes, not rewrites.

---

## 4. Phase 2 — Target Cloud Architecture (AWS_DEPLOYMENT.md, unchanged in intent)

Phase 2 is the AWS migration exactly as scoped in `docs/AWS_DEPLOYMENT.md` §§2–16, now explicitly marked as **not started** (Gap Category A). Recommended sequencing relative to Phase 1:

1. Do **not** start Phase 2 until Phase 1's tenant-sandbox and improvement-memo logic exist — porting business logic once is cheaper than porting it twice.
2. Phase 2's `shared/aws/` modules and per-service `lambda_handler.py` are additive — they can be introduced service-by-service behind the existing Dockerfile-based deploy without a big-bang cutover, exactly as `AWS_DEPLOYMENT.md` §15 already proposes.
3. The one Phase-1 decision that materially affects Phase 2 cost/design: implementing real Postgres RLS now (Gap A11) means the Aurora RLS pattern in `AWS_DEPLOYMENT.md` §5 is a lift-and-shift, not new design work, when Phase 2 begins.

No changes to `AWS_DEPLOYMENT.md`'s technical content are recommended based on this audit — it is internally consistent and well-reasoned as a target design. The only correction needed is administrative: strike the claim that `infrastructure/terraform/` "already aligns" (Gap A1) since that directory doesn't exist.

---

## 5. Architecture Decision Records (summary)

| ADR | Decision | Rationale |
|---|---|---|
| ADR-1 | Fix Category D mismatches before adding Category C net-new features | Customers are already told D-items work; that's a trust/support-ticket risk, higher priority than net-new roadmap items |
| ADR-2 | Implement tenant sandboxing via existing Keycloak + string-prefixed `tenant_id`, not a new identity system | Matches `AWS_DEPLOYMENT.md`'s own pattern; avoids a second migration later |
| ADR-3 | Keep `eval`'s RAG-quality-scoring scope intact; add `DealOutcome` as a new, separate model | Avoids overloading a well-tested service with an unrelated responsibility; keeps the mismatch fix additive, not a rewrite |
| ADR-4 | Treat AWS migration (Phase 2) as strictly sequenced after Phase 1 sandbox/tenant work | Prevents doing tenant-isolation design twice |
| ADR-5 | Do not build LinkedIn scraping for founder background checks without legal review | ToS/compliance risk flagged during audit, not an engineering blocker |

---

## 6. Traceability to Gap Analysis

Every row in this document's Section 3.2 table maps 1:1 to a finding in [GAP_ANALYSIS.md](GAP_ANALYSIS.md) Section D and B. Section 4 maps 1:1 to Section A. See that document for the underlying code evidence (file paths, line numbers) behind every claim made here.
