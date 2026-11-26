# F01 Tenant Isolation — Design

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G2 not yet approved · Targets the as-built stack.

## 1. Components

| Component | Change | File(s) |
|---|---|---|
| Tenant-bound session | New dependency `get_tenant_db(user)`; a SQLAlchemy `after_begin` session event runs `SELECT set_config('app.current_tenant', :tid, true)` on **every** transaction (so a mid-request commit cannot drop the context). Existing `get_db` kept only for non-tenant tables, then removed. | `shared/db/session.py` |
| RLS migrations | One Alembic migration per service: `ENABLE` + `FORCE ROW LEVEL SECURITY`; policy `USING (tenant_id = current_setting('app.current_tenant', true)) WITH CHECK (same)`. Services without `alembic/` (risk, approval, agent-runtime) [code: directory listing] need migration tooling first (F01-T02). | `services/*/alembic/versions/` |
| DB roles | `vcos_owner` (DDL, migrations, operator) and one `svc_<name>` login role per service (DML only, `NOSUPERUSER NOBYPASSRLS`). Compose and `.env.example` updated; superuser kept only for container init. | `infrastructure/docker/postgres/init.sql`, `.env.example`, compose |
| Startup role check | On service start, query `pg_roles` for the connected role; refuse to start if `rolsuper` or `rolbypassrls`. | `shared/db/session.py` |
| JWT hardening | `jwt.decode(..., audience=ALLOWED_AUDIENCES)`; tenant from `tenant_id` only (opt-in `org_id`); JWKS refresh on unknown `kid` with 60 s minimum interval; generic 401 message. | `shared/auth/middleware.py` |
| Event tenancy | Consumer wrapper: parse `BaseEvent`, bind `tenant_id` into a tenant session, dead-letter to `vc.ingestion.deadletter` [doc: docs/GAP_ANALYSIS.md §A6] when missing. | `shared/events/`, `services/{entity,rag}/app/consumers/` |
| Cache scoping | `_text_cache_key(tenant_id, text)` → `t:{tenant}:emb:{sha256}`. | `services/rag/app/core/embedder.py` |
| Sandbox rules | `CurrentUser.tenant_class` derived from tenant id prefix; VC-firm RAG/entity/screening queries add `NOT LIKE 'startup-sandbox:%'` defensively; route guard for F01-NR-11. | `shared/auth/`, rag/entity/screening query layers |

## 2. Data flow (request)
```
Bearer JWT → verify sig + aud → CurrentUser{tenant_id, tenant_class}
  → get_tenant_db(user): session.begin → after_begin: set_config(tenant, local)
  → handler queries (app filter kept as defense in depth)
  → Postgres RLS filters rows → response
```
Event flow: `Kafka → wrapper(BaseEvent) → tenant session → handler`.

## 3. Threat model (STRIDE, tenancy focus)

| Threat | Vector | Mitigation | Requirement |
|---|---|---|---|
| Spoofing tenant | Tenant id in body/query/document | Tenant only from verified token or event envelope (R-TEN-02) | F01-NR-01, 05 |
| Token from another client | No audience check today | Audience allow-list | F01-NR-05 |
| Info disclosure via missed filter | Developer omits `.where(tenant_id…)` | RLS forced; app filter remains | F01-NR-02 |
| RLS bypass | Superuser / BYPASSRLS role | Non-superuser roles + startup check | F01-NR-04 |
| Context loss | Commit starts a new transaction without tenant | `after_begin` re-bind; unbound → 0 rows | F01-NR-01, 03 |
| Context bleed | Pooled connection reused across tenants | `is_local=true` (transaction-scoped) + concurrency test | F01-NR-14 |
| SQL injection via tenant | f-string `SET LOCAL` (pattern in AWS_DEPLOYMENT §5) | Bound parameter to `set_config` | R-TEN-05 |
| Side channel | Shared embedding cache reveals another tenant embedded exact text | Tenant-prefixed key | F01-NR-09 |
| Event forgery | Event without/with wrong tenant | Envelope required; producer sets from session | F01-NR-08 |
| Error leakage | `Invalid token: {exc}` [code: shared/auth/middleware.py:51] | Generic message; detail to server log only | F01-NR-07 |

## 4. Test design
- **Layer-isolation tests:** for each service with tenant tables, seed tenants A and B with synthetic rows; run a handler path with the application filter *patched out* → B's rows must not appear (proves RLS alone holds).
- **Fail-closed tests:** unbound session, empty tenant, missing event tenant.
- **Adversarial suite:** TC-SEC-01…10 [doc: docs/testing/TEST_CASES.md §3] against Postgres, Qdrant, Neo4j, Redis.
- **Concurrency:** interleave 200 requests from A and B against one instance; assert zero mixed responses.

## 5. Traceability
| Requirement | Component | Task |
|---|---|---|
| NR-01, 03, 14 | tenant-bound session | F01-T03, T04, T10 |
| NR-02 | RLS migrations | F01-T02, T05 |
| NR-04 | DB roles + startup check | F01-T06 |
| NR-05–07 | JWT hardening | F01-T07 |
| NR-08 | event tenancy | F01-T08 |
| NR-09 | cache scoping | F01-T09 |
| NR-10, 11 | sandbox rules | F01-T12 |
| NR-12 | auth-denial logging | F01-T07 |
| NR-13 | erasure | F01-T11 |
| (inventory findings) | IDOR fixes | F01-T14 |

## 6. Tenant inventory (F01-T01, 2026-11-15)

Method: grep + reading of `services/*/app/**` (tests excluded). Every row cites code read in this task.

### 6.1 Tenant tables — 31 models, all inherit `TenantAwareBase`
No model defines its own `tenant_id` or a non-tenant base; no shared/"system" tenant rows were found (the `"system"` strings at `services/memo/app/core/memo_orchestrator.py:162,175` and `services/risk/app/core/risk_service.py:39` are actor names, not tenants).

| Service | Tables | Alembic dir |
|---|---|---|
| agent-runtime | `workflows`, `execution_traces`, `agent_definitions` | **none** |
| approval | `review_items`, `decisions`, `annotations` | **none** |
| entity | `canonical_entities`, `entity_mentions` | yes |
| eval | `eval_datasets`, `eval_results`, `metric_records` | yes |
| financial | `financial_snapshots`, `financial_anomalies` | yes |
| iam | `iam_audit_log` | yes |
| ingestion | `connectors`, `ingestion_jobs`, `raw_documents` | yes |
| market-intel | `market_analyses`, `competitors` | yes |
| memo | `memos`, `memo_templates`, `memo_versions` | yes |
| portfolio | `portfolio_alerts`, `portfolio_health_scores`, `watchlist_configs` | yes |
| rag | `document_chunks` | yes |
| risk | `risk_assessments`, `risk_flags` | **none** |
| screening | `startups`, `score_results`, `scorecard_templates` | yes |

Evidence: `__tablename__` and class lines in `services/*/app/models/*.py` (grep 2026-11-15). DB sessions come from `shared/db/session.py:get_db` in all 16 router/consumer modules that touch the DB.

### 6.2 Query scan — statements without a tenant filter

| # | Location | Statement | Exposure | Severity |
|---|---|---|---|---|
| 1 | `services/agent-runtime/app/core/workflow_engine.py:109` via `api/workflows.py:41-51` | `select(Workflow).where(Workflow.id == workflow_id)` | any tenant reads another tenant's workflow status by id | **Blocker** |
| 2 | `services/agent-runtime/app/core/execution_tracer.py:48-52` via `api/workflows.py:54-62` | `select(ExecutionTrace).where(workflow_id == …)` | any tenant reads another tenant's step trace by id | **Blocker** |
| 3 | `services/agent-runtime/app/core/workflow_engine.py:95` via `api/workflows.py:65-78` | `select(Workflow).where(Workflow.id == workflow_id)` then sets `cancelled` | any tenant cancels another tenant's workflow by id | **Blocker** |
| 4 | `services/eval/app/core/eval_runner.py:50-55` | `select(EvalDataset).where(EvalDataset.id == dataset_id)` — ignores `config.tenant_id` (`:43`) | eval run over another tenant's dataset by id | **Blocker** |
| 5 | `services/ingestion/app/api/router.py:108-133` | ingests client-supplied `body.s3_key` with no check that it starts with `tenants/{caller tenant}/` | import another tenant's uploaded object if its key is known | **Blocker** |
| 6 | `services/entity/app/api/router.py:170-172` | mentions re-assigned by `entity_id` only (source entity is tenant-checked at `:147-151`) | defense-in-depth gap only | Minor |

Checked and **not** issues: eval results listing filters by tenant (`services/eval/app/api/router.py:224-236`); RAG chunk delete filters by tenant (`services/rag/app/core/rag_service.py:297-300`); count sub-queries derive from already-filtered base statements; remaining "`.get(`" hits are Python `dict.get`. All six findings share one root cause — no DB-enforced isolation — and are fixed at the application layer by F01-T14 now; RLS (F01-T05) is the backstop.

### 6.3 Other stores and flows
| Store / flow | Current behaviour | Evidence | Status |
|---|---|---|---|
| Kafka consumers (entity, rag) | use `event.tenant_id` and tenant-filtered SQL | `services/entity/app/consumers/ingestion_consumer.py:58-97`; `services/rag/app/consumers/ingestion_consumer.py:103-182` | OK; no reject-on-missing-tenant yet (F01-T08) |
| Kafka producers | ingestion, entity, screening publish events | `services/ingestion/app/core/ingestion_service.py:209,224`; `services/entity/app/core/entity_service.py:215`; `services/screening/app/core/screening_service.py:170` | `[UNVERIFIED]` that each event's tenant comes from the session — check in F01-T08 |
| S3 object keys | `tenants/{tenant_id}/raw/{uuid}/{filename}` | `services/ingestion/app/core/s3_client.py:51` | OK on write; read path unguarded (finding 5); filename not sanitised |
| BM25 in-memory index | keyed by tenant | `services/rag/app/core/bm25_index.py:76-77` | OK |
| Redis embedding cache | `emb:{sha256}` — not tenant-scoped | `services/rag/app/core/embedder.py:16-19` | gap (F01-T09) |
| Qdrant / Neo4j | tenant filter / tenant property | [doc: docs/GAP_ANALYSIS.md §A7, §A8] | OK per audit; tests in F01-T13 |
| Tenant erasure | no code (grep `erase|purge|gdpr|delete_tenant` finds only compliance-checklist text in risk) | grep 2026-11-15 | Not built (F01-T11) — resolves F01-PR-09 |
| Storage prefix isolation (F01-PR-07) | keys prefixed; no IAM/session policy | as above | Partial — resolves F01-PR-07 |

### 6.4 Migrations (found while starting F01-T02, 2026-11-15)
| Fact | Evidence |
|---|---|
| No service has any migration version file (all `alembic/versions/` empty or absent) | directory listing of `services/*/alembic/versions` |
| Only `services/eval` has `alembic.ini`; portfolio has `alembic/` but no `env.py`; risk, approval, agent-runtime have no `alembic/` | same listing |
| Nothing creates tables at runtime — `create_all` appears only in `services/eval/tests/integration/test_eval_api.py:45` | grep `create_all` |
| All services share database `vcos` (`DATABASE_URL`, `.env.example:33`); separate Alembic setups would share the default `alembic_version` table and autogenerate would propose dropping other services' tables | design inference from the above |
| `make migrate` runs `alembic upgrade head … 2>/dev/null \|\| true`, hiding failures, and omits market-intel | [code: Makefile `migrate` target] |

Consequence: on a fresh stack every service's queries fail ("relation does not exist"). Design for T02: one shared Alembic helper (`shared/db/alembic_env.py`) used by every service's `env.py` — imports all of the service's models, uses version table `alembic_version_<service>`, and filters autogenerate/compare to the service's own tables.
