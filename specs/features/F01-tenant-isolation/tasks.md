# F01 Tenant Isolation — Tasks

**Status:** In progress (updated 2026-11-15). Each task needs an EVAL record (`specs/system/skill.md` §4) before the next starts. "Done" is used only with evidence (rule R-EV-05).

| ID | Task | Requirements | Tests / proof | Agent | Depends | Status |
|---|---|---|---|---|---|---|
| F01-T01 | Inventory: tenant tables per service, all stores/caches/consumers, S3 usage, any erasure code; resolve PR-01/07/09 `[UNVERIFIED]` | PR-01, PR-07, PR-09 | Inventory table added to `design.md` as a new §6, with code evidence | evidence-auditor | — | Done 2026-11-15 — `design.md` §6; EVAL below |
| F01-T02 | Working Alembic for **all 13 services** (scope widened 2026-11-15 — see `design.md` §6.4): `alembic.ini` + `env.py` per service, per-service version table, autogenerate limited to the service's own tables, and an initial migration creating every table from the models | NR-02 | on a fresh Postgres 16: `alembic upgrade head` for all 13 creates all 31 tables + 13 version tables; `downgrade base` removes them; re-running upgrade is a no-op | implementer | T01 | Done 2026-11-15 — `tools/db/verify_migrations.ps1` 7/7 checks pass (EVAL below) |
| F01-T03 | `get_tenant_db` + `after_begin` re-bind in `shared/db/session.py` | NR-01, NR-03 | unit tests: bound value, re-bind after commit, unbound → 0 rows | implementer | T01 | Done 2026-11-15 (EVAL below; "unbound → 0 rows" needs RLS, proven in T05) |
| F01-T04 | Switch every service's tenant-table dependencies to `get_tenant_db` | NR-01 | each service's existing tests still pass; static check | implementer | T03 | Done 2026-11-15 (EVAL below; consumers are T08) |
| F01-T05 | RLS migration per service (portfolio first) | NR-02 | layer-isolation test per service; catalog check | implementer | T02, T04 | Done 2026-11-15 (EVAL below; enforced at runtime only after T06 + T08) |
| F01-T06 | Non-superuser roles, `.env.example`/compose updates, startup role check | NR-04 | service refuses superuser role (test) | implementer | T03 | Done 2026-11-15 (EVAL below; full compose stack not run — F17) |
| F01-T07 | JWT hardening + generic 401 + denial logging | NR-05, NR-06, NR-07, NR-12 | unit tests for aud, org_id, kid rotation, response body, log fields | implementer | — | Done 2026-11-15 — 18 new tests pass; iam unit 40/40 (EVAL below) |
| F01-T08 | Consumer tenancy wrapper for entity and rag consumers; verify producers take tenant from session | NR-08 | consumer tests incl. missing tenant → dead-letter | implementer | T03 | Done 2026-11-15 (EVAL below; incl. live Kafka round trip) |
| F01-T09 | Tenant-prefixed embedding cache key | NR-09 | unit test: same text, two tenants → two keys | implementer | — | Done 2026-11-15 — `test_embedder.py` 11/11 passed (EVAL below) |
| F01-T10 | Concurrency isolation test | NR-14 | TC-SEC-09 | evaluator | T05 | Done 2026-11-15 (EVAL below; mutation-checked) |
| F01-T11 | Tenant erasure endpoint (operator-only, audited) | NR-13 | TC-SEC-08 | implementer | T05, T09 | Done 2026-11-15 (EVAL below; S3 tested with moto, not a real S3/MinIO) |
| F01-T12 | Tenant class + sandbox exclusion + startup route guard | NR-10, NR-11 | TC-SEC-01, 03, 04, 05, 06 | implementer | T05 | Done 2026-11-15 (EVAL below; also TC-SEC-02, 07) |
| F01-T13 | Full verification in CI; update `docs/GAP_ANALYSIS.md` §A11 with evidence | all | G5 + G6 records | evaluator, evidence-auditor | T01–T12, T14, SYS-T01 | Partial 2026-11-15 — full strict verification run locally (EVAL below) and §A11 updated; CI workflow written but never run on GitHub (no repository) |
| F01-T14 | Fix the 5 Blocker cross-tenant lookups and the Minor mention gap found by T01 (`design.md` §6.2): agent-runtime status/trace/cancel, eval dataset load, ingestion confirm S3-key prefix + filename sanitising, entity mention filter | NR-01, NR-03 | unit tests proving each statement filters by the caller's tenant and that a foreign S3 key is rejected | implementer | T01 | Done 2026-11-15 — findings 1–5 (EVAL below); finding 6 + a further unfiltered mention load tested on real Postgres, RLS and app-only (EVAL F01-T13) |

## Evaluation records

### EVAL F01-T01 — 2026-11-15
- Agent: Claude Code (acting as evidence-auditor) · Evaluator: self-check by re-reading every cited line · Approver: pending (no named human approver yet)
- Inputs: `services/*/app/**` (tests excluded), `shared/models/base.py`, `shared/db/session.py`, F01-PR-01/07/09
- Checks:
  - [x] Every tenant table listed — 31 models, 31 `__tablename__` entries, all `TenantAwareBase` (grep of `services/*/app/models/*.py`)
  - [x] Statements without tenant filter identified — scripted scan of `select(`/`update(`/`delete(` with an 8-line window, plus manual reading of each hit; 6 findings, 5 Blocker
  - [x] Stores/caches/consumers/producers/S3/erasure covered — `design.md` §6.3
  - [x] F01-PR-01 resolved: Implemented for all 31 tables · F01-PR-07: Partial (prefixed keys, unguarded read) · F01-PR-09: Not built
  - [ ] Producer tenant source — left `[UNVERIFIED]`, moved to F01-T08
- Commands run: ripgrep searches listed in §6; PowerShell scan of SQL statements → 31 raw hits, 25 dismissed as `dict.get` / filtered statements after reading.
- Tenancy/PII/injection review: 5 Blocker cross-tenant lookups (agent-runtime ×3, eval ×1, ingestion ×1) → F01-T14.
- Result: PASS for the inventory deliverable (it is a document; no code changed). Limitation: the 8-line window scan can miss filters built far from the statement; findings were confirmed by reading code, but absence of other issues is not proven — RLS (T05) is the backstop.
- Next: F01-T14 (fix Blockers), then T07 and T09 (no DB needed), then T03 onward (need Postgres for real tests).

### EVAL F01-T14 — 2026-11-15
- Agent: Claude Code (implementer) · Evaluator: test runs below · Approver: pending
- Changes:
  - `services/agent-runtime/app/core/workflow_engine.py` — `get_status`, `cancel_workflow` take required keyword `tenant_id` and filter `Workflow.tenant_id`
  - `services/agent-runtime/app/core/execution_tracer.py` — `get_trace` same, filters `ExecutionTrace.tenant_id`
  - `services/agent-runtime/app/api/workflows.py` — passes `tenant_id=user.tenant_id` to all three
  - `services/eval/app/core/eval_runner.py` — `_load_dataset` requires `tenant_id`, caller passes `config.tenant_id`
  - `services/ingestion/app/core/s3_client.py` — `tenant_prefix`, `safe_filename`, `assert_key_owned_by`; presign key uses sanitised filename
  - `services/ingestion/app/api/router.py` — confirm rejects foreign/malformed keys with 403; invalid filename → 400
  - `services/entity/app/api/router.py` — mention re-assignment also filters `EntityMention.tenant_id`
- Tests added: `services/agent-runtime/tests/unit/test_tenant_scoping.py`, `services/agent-runtime/tests/integration/test_workflow_tenant_api.py`, `services/eval/tests/unit/test_eval_runner_tenancy.py`, `services/ingestion/tests/unit/test_s3_key_ownership.py`; existing agent-runtime tests updated to pass `tenant_id`.
- Commands run (venv `.venv`, Python 3.14.6, `ANTHROPIC_API_KEY` dummy):
  - agent-runtime `pytest tests/unit/test_tenant_scoping.py tests/unit/test_execution_tracer.py …::TestWorkflowEngineCancelWorkflow …::TestWorkflowEngineGetStatus` → **18 passed**
  - agent-runtime `pytest tests/integration/test_workflow_tenant_api.py` → **4 passed**
  - eval `pytest tests/unit/test_eval_runner_tenancy.py` → **3 passed**
  - ingestion `pytest tests/unit/test_s3_key_ownership.py` → **17 passed**; full ingestion unit suite → **64 passed**
  - entity: `py_compile app/api/router.py` → compiles (entity dependencies not installed; no behavioural test)
- Full-suite context (not caused by this task, see SYS-T15/T16): agent-runtime unit 36 passed / 4 failed (`TestWorkflowEngineRunWorkflow` — tests patch module names but `_HANDLERS` holds the originals); eval unit 43 passed / 4 failed (structlog `PrintLogger` has no `name`).
- Tenancy review: the queries now filter by the caller's tenant; this is application-layer only — RLS (T05) still required. Tests use a mocked DB session, so they prove the SQL sent, not database behaviour.
- Result: **PARTIAL** — findings 1–5 PASS with tests; finding 6 not behaviourally tested.
- Next: test finding 6 when entity dependencies are installed; continue with T09, T07.

### EVAL F01-T09 — 2026-11-15
- Agent: Claude Code (implementer) · Approver: pending
- Changes: `services/rag/app/core/embedder.py` — `_text_cache_key(tenant_id, text)` → `t:{tenant}:emb:{sha256}`, empty tenant raises `ValueError`; `embed_text` / `embed_batch` take required keyword `tenant_id`. Callers pass the tenant: `services/rag/app/core/retriever.py` (`tenant_id` param), `services/rag/app/api/router.py` (`user.tenant_id`), `services/rag/app/core/rag_service.py` (`tenant_id` param).
- Tests: `services/rag/tests/unit/test_embedder.py` updated + 5 new (two tenants → two keys; empty/None tenant fails closed ×2; shared in-memory cache — tenant B misses tenant A's entry; keyword-only signature).
- Commands run: rag `pytest tests/unit/test_embedder.py -v` → **11 passed**; `py_compile` retriever/rag_service/router → OK; full rag unit suite → 49 passed, 1 failed (`test_chunkers.py::test_paragraph_chunker_max_words_respected` — chunker code untouched; logged as SYS-T17).
- Operational note: entries cached under the old `emb:` key are no longer read and expire within the 7-day TTL (`CACHE_TTL`).
- Result: **PASS**.

### EVAL F01-T07 — 2026-11-15
- Agent: Claude Code (implementer) · Approver: pending
- Changes:
  - New `shared/auth/jwt_policy.py` — one rule set for both validation paths: RS256; audience allow-list via `aud` ∩ `JWT_ALLOWED_AUDIENCES` or `azp` ∈ list (default `vc-os-api,vc-os-frontend`); tenant from `tenant_id` only (`org_id` only if `ALLOW_ORG_ID_TENANT=true`); `UnknownSigningKey` on unknown `kid`; fixed public error strings. `CurrentUser` moved here and re-exported by the middleware.
  - `shared/auth/middleware.py` — uses the policy; JWKS refresh only on unknown `kid`, at most once per 60 s; 401 bodies generic; denials (401 and 403) logged to logger `vcos.auth` with reason, status, route, sub, tenant — no email or token content.
  - `services/iam/app/core/token_exchange.py` — same policy; rate-limited refresh only on unknown `kid` (previously refreshed on any decode error); 401/503 bodies no longer include exception text.
  - Test fixture `services/iam/tests/unit/test_jwt_validation.py::_make_token` now includes `azp` (real Keycloak access tokens carry it).
- Commands run: shared `pytest tests/test_jwt_policy.py tests/test_logging.py` → **20 passed** (18 JWT + 2 logging); iam `pytest tests/unit/test_jwt_validation.py tests/unit/test_rbac.py` → **15 passed**; iam unit suite → **40 passed**; shared suite → 28 passed, 1 failed (SYS-T02, pre-existing).
- Found and fixed on the way (SYS-T16): every structlog call at INFO+ raised `AttributeError` (stdlib `add_logger_name` with `PrintLoggerFactory`), and the factory held a stale stdout. After the fix eval unit suite → **47 passed** (was 43/4).
- Not verified: behaviour against a real Keycloak token — whether access tokens carry `azp`/`aud` as assumed needs the running stack (F17). Issuer (`iss`) is still not verified by either path; recorded as F01 follow-up below.
- Result: **PASS** (unit level).

### EVAL F01-T02 — 2026-11-15
- Agent: Claude Code (implementer) · Approver: pending
- Scope widened (spec updated first): no service had any migration; only eval had `alembic.ini`; nothing created tables (`design.md` §6.4).
- Changes:
  - New `shared/db/alembic_env.py` — imports all of a service's models, uses `DATABASE_URL` (asyncpg), per-service version table `alembic_version_<service>`, and an `include_object` filter so each service compares only its own tables.
  - For all 13 services: `alembic.ini`, `alembic/env.py` (calls the shared helper; replaces 9 inconsistent env files; portfolio had none), `alembic/script.py.mako`, and an autogenerated initial migration `alembic/versions/20261115_*_initial_schema.py` — 31 tables total, matching the §6.1 inventory.
  - `Makefile` `migrate` now covers all 13 services (market-intel was missing) and stops on failure (was `2>/dev/null || true`); new `verify-migrations` target.
  - New `tools/db/verify_migrations.ps1` — throwaway Postgres 16 container (port 55432, applies `infrastructure/docker/postgres/init.sql`), never touches compose volumes.
- Command run: `tools/db/verify_migrations.ps1 -KeepContainer` → 7/7 PASS: upgrade all 13; 31 tables; 13 version tables; `alembic check` no drift / no foreign drops in every service; second upgrade no-op; `downgrade base` → 0 tables; re-upgrade → 31.
- Review notes: autogenerated DDL read for portfolio; all tables carry indexed `tenant_id NOT NULL`. `watchlist_configs.startup_id` is unique across all tenants (not per tenant) — harmless with random UUIDs but recorded for T05 review.
- Not covered: running migrations inside the compose stack (no step exists — F17-T08); RLS (T05).
- Result: **PASS**.

### EVAL F01-T03 — 2026-11-15
- Agent: Claude Code (implementer) · Approver: pending
- Changes (`shared/db/session.py`): `TenantSession` sync-session class with an `after_begin` listener that runs `SELECT set_config('app.current_tenant', :tenant_id, true)` (bound parameter, transaction-local) at the start of **every** transaction and raises if no tenant is set; `make_tenant_sessionmaker()`, `TenantSessionLocal`, `tenant_session(tenant_id)` context manager (fails closed on empty tenant; commit/rollback), and FastAPI dependency `get_tenant_db(user)` whose only input is the verified `CurrentUser`. `get_db` kept, documented as tenant-less.
- Tests: `shared/tests/test_tenant_session.py` (10): empty/None tenant rejected; dependency takes only `user`; real Postgres — value bound inside the transaction; re-bound after `commit()`; **no leak** to the next user of the same pooled connection (pool_size=1); plain session has no tenant; 8 concurrent tenants × 20 sessions each see only their own value; SQL-injection string stored verbatim and `raw_documents` still exists.
- Command: `shared> pytest tests` with `VCOS_TEST_DATABASE_URL=…:55432` → **53 passed**.
- Not covered here: "unbound session sees 0 rows" needs RLS policies — proven in T05.
- Result: **PASS**.

### EVAL F01-T04 — 2026-11-15
- Agent: Claude Code (implementer) · Approver: pending
- Changes:
  - Every route in all 13 services' `app/api/*.py` now uses `Depends(get_tenant_db)` instead of `get_db` (13 router modules + IAM). IAM `POST /v1/auth/token` receives the token in the body, so it writes its audit row inside `tenant_session(<tenant of the validated token>)`.
  - Test overrides in 13 integration suites re-keyed to `get_tenant_db`.
- Defects found and fixed while proving "existing tests still pass" (all pre-dated T04; several suites had never run in this venv):
  1. **`require_roles` required ALL listed roles** (`shared/auth/middleware.py`) while every call site lists alternatives (e.g. `require_roles("analyst","partner","admin")`). Analysts were denied RAG indexing and screening runs; the audit log needed admin **and** partner. Now ANY-of; empty role list is a `ValueError`. IAM tests that encoded ALL-of rewritten (`test_rbac.py`). Fail-closed before, so no data was exposed.
  2. Entity `fuzzy_name_score` — rapidfuzz ≥3 has no default processor, so "Open AI" vs "OpenAI" scored 0.62 and case mattered; duplicates would not merge. Now normalised (lower-case, punctuation stripped) and max of token-sort and space-free ratio.
  3. Test fixes: ingestion confirm-upload test used another tenant's S3 key (correctly 403 since F01-T14); entity tests built models with `__new__` (bypasses SQLAlchemy instrumentation); market-intel 404 message assertion; RAG invalid-UUID delete test now uses an admin (an analyst correctly gets 403 first).
  4. Undeclared test deps added: `aiosqlite` (eval dev), `pytest-httpx` (screening dev). Installed declared-but-missing `rapidfuzz`, `neo4j` in the venv.
- New tests: `shared/tests/test_no_unbound_sessions_in_routes.py` (static: no `get_db` in any `services/*/app/api/*.py`); `services/iam/tests/integration/test_token_exchange_audit_db.py` (real Postgres: audit insert runs with `app.current_tenant` = token's tenant; row stored under that tenant).
- Commands (with `VCOS_TEST_DATABASE_URL`, `OTEL_SDK_DISABLED=true`), per suite `pytest tests`: shared **55**, agent-runtime **44**, approval **16**, entity **47**, eval **57**, financial **41**, iam **52**, ingestion **79**, market-intel **17**, memo **17**, portfolio **18**, rag **80**, risk **24**, screening **24** → **all passed, 0 failed** (571 total).
- Not covered: Kafka consumers still use `AsyncSessionLocal` (entity `ingestion_consumer.py`, rag `main.py`) — T08. Routes are tenant-bound but nothing *enforces* it in Postgres until RLS (T05) and non-superuser roles (T06).
- Result: **PASS**. Feature F01 status remains **Partial** (rule R-EV-06).

### EVAL F01-T05 — 2026-11-15
- Agent: Claude Code (implementer) · Approver: pending
- Changes:
  - `shared/db/rls.py` — one policy definition for all services: `ENABLE` + `FORCE ROW LEVEL SECURITY`, policy `tenant_isolation FOR ALL USING/WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''))` (NULLIF: an unset or ended setting matches nothing); `enable_tenant_rls` / `disable_tenant_rls` for migrations; catalog query `UNPROTECTED_TENANT_TABLES_SQL`.
  - 13 migrations `services/*/alembic/versions/20261115_*_tenant_rls.py` covering all 31 tenant tables (each service only its own tables).
  - Finding fixed: `watchlist_configs.startup_id` was unique across all tenants → under RLS a cross-tenant existence oracle. Now `UNIQUE (tenant_id, startup_id)` (model + migration `3c9e51d2a7b4`).
  - Finding fixed: portfolio read schemas declared UUID columns as `str`, so **every successful portfolio read/write returned 500** (`ResponseValidationError`); mocked tests had hidden it. Now `uuid.UUID` (JSON unchanged). Other services were checked: they convert with `str()` explicitly.
  - `tools/db/verify_migrations.ps1` gains RLS catalog check, step-downgrade below `tenant_rls` (policies removed, tables kept) and re-apply.
- Shared tables check: no table holds platform-wide rows; every query filters by its own tenant and built-in defaults live in code, so strict RLS on all 31 tables is safe.
- Tests:
  - `shared/tests/test_rls_isolation.py` (8, catalog-driven over **every** tenant table, run as non-superuser probe role, no application filter): catalog protected (31/31); probe role not superuser/bypassrls; bound tenant sees only its rows; unbound session sees 0 rows; cannot update/delete other tenant's rows (B's rows verified intact); insert for another tenant → RLS error; moving own row to another tenant → RLS error; empty-string setting matches nothing.
  - **Mutation check:** RLS disabled on `startups` → 4 of 8 tests failed naming `startups`; restored.
  - `services/portfolio/tests/integration/test_portfolio_rls_db.py` (2): real portfolio API on Postgres as the probe role — watchlist round trip isolated; tenant B can create its own config for the same startup id; ORM query **without** the tenant filter returns only own rows.
- Commands: `tools/db/verify_migrations.ps1 -KeepContainer` → **10/10 PASS**; all suites with `VCOS_TEST_DATABASE_URL` → shared 63, agent-runtime 44, approval 16, entity 47, eval 57, financial 41, iam 52, ingestion 79, market-intel 17, memo 17, portfolio 20, rag 80, risk 24, screening 24 → **581 passed, 0 failed**.
- Not covered / limits: services still connect as superuser `vcosadmin`, which **bypasses RLS** — RLS is enforced at runtime only after T06 (non-superuser roles). T08 must land with T06: the entity and rag Kafka consumers use unbound sessions and would read 0 rows under RLS. Per-service API end-to-end under RLS exists for portfolio only; the other 12 services are covered at the database layer by the catalog-driven test.
- Result: **PASS** for T05 as specified. F01 remains **Partial**.

### EVAL F01-T06 — 2026-11-15
- Agent: Claude Code (implementer) · Approver: pending
- Changes:
  - `shared/db/roles.py` — `vcos_owner` (owns tables, runs migrations) and one `svc_<service>` login role per service; table map for all 31 tables; declared cross-service reads (entity, rag → `raw_documents` SELECT).
  - `shared/db/provision.py` — idempotent provisioning as superuser: roles `LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION`; passwords via server-side `format('%L')`; `REVOKE CREATE ON SCHEMA public FROM PUBLIC`; ownership → `vcos_owner`; per role: revoke all, then DML on own tables only + declared reads; fails on any table missing from the map.
  - `shared/db/role_check.py` — `assert_unprivileged_db_role()`; called first in the lifespan of all 13 services (ingestion converted from `on_event` to a lifespan). No override switch.
  - `shared/db/alembic_env.py` — migrations use `MIGRATION_DATABASE_URL` (owner) when set.
  - `tools/db/setup_database.py` (+ `make db-setup`): roles → migrations as `vcos_owner` → grants → checks (RLS forced, no privileged roles, owner owns all). Engines use `hide_parameters=True` — the first run printed a password inside a SQLAlchemy error; fixed and re-checked (no password in output).
  - Compose: one-shot `db-setup` job (`infrastructure/docker/db-setup/Dockerfile`); each of the 13 services gets `DATABASE_URL` with its own `svc_<service>` role and waits for `db-setup` to complete. `.env.example`: `VCOS_DB_OWNER_PASSWORD`, `VCOS_SVC_DB_PASSWORD`, optional per-service overrides.
  - Found and fixed: `shared/pyproject.toml` wheel `include` lacked `documents` (added in F27) — editable installs worked, a non-editable build would have missed it.
- Tests / runs:
  - `tools/db/setup_database.py` on a fresh Postgres 16 (port 55433): 13 migrations as non-superuser `vcos_owner`, checks pass, exit 0; second run idempotent, exit 0.
  - `db-setup` image built and run against an emptied schema: 44/44 tables owned by `vcos_owner`, checks pass, exit 0.
  - `docker compose config`: valid; 13 per-service role URLs; missing `VCOS_SVC_DB_PASSWORD` fails with a clear message.
  - `shared/tests/test_db_roles.py` (9): role map = every service's models; one owner per table (31); cross-service SQL = declared reads; roles unprivileged; **privilege matrix 13 roles × 31 tables × 7 privileges exactly as declared**; owner owns all; `svc_portfolio` denied CREATE/DROP/ALTER (disable RLS)/foreign SELECT; startup check accepts svc role and rejects superuser; provisioning idempotent.
  - `services/portfolio/tests/integration/test_startup_role_check.py` (2): real uvicorn process **exits** as superuser with `PrivilegedDatabaseRole … SUPERUSER` (no credentials in output); **starts and serves `/health`** as `svc_portfolio`.
- Not covered: the full compose stack has not been brought up (F17); infra containers (Keycloak, Temporal, Langfuse) still use the superuser — outside NR-04 (services) but recorded as follow-up; per-environment secret storage for role passwords is F18/F19-NR-09.
- Result: **PASS**.

### EVAL F01-T08 (+ SYS-T14) — 2026-11-15
- Agent: Claude Code (implementer) · Approver: pending
- Changes:
  - `shared/events/consumer.py` — `TenantEventConsumer`: validates each message (non-object, missing/blank/non-string tenant, schema-invalid → dead-letter with reason), runs the handler in `tenant_session(event.tenant_id)` (RLS applies), commits **per message** only after success or dead-lettering, retries failures by seeking back (`max_attempts`, backoff) then dead-letters `processing_failed`; if dead-lettering fails nothing is committed. Never-raising JSON deserializer. Logs carry no payload.
  - `shared/events/schemas.py` — `DeadLetterEvent` (reason, tenant if usable, partition/offset, attempts, exception **type** only, original payload or preview).
  - entity and rag consumers rebuilt on it (rag `main.py` passes `TenantSessionLocal`). Previously both used unbound sessions (would read 0 rows under RLS with service roles), had no tenant check, and a failed message was skipped without commit until restart.
  - **SYS-T14 (ingestion producer):** the event is now published **after** the commit (before, a consumer could load the row before it was committed → "not found" → offset committed → document never indexed); `publish()` (synchronous) runs via `asyncio.to_thread` instead of being awaited (raised `TypeError` after every send); publish failure → job `publish_failed` with reason; failed ingestion dead-letters a valid `DeadLetterEvent` (old event had `document_id=""` and never validated). Producers' tenant: ingestion and screening take it from the verified user, entity from the consumed event's envelope (checked in code).
- Tests:
  - `shared/tests/test_event_consumer.py` (15): 7 invalid-event cases; deserializer; undecodable → preview-only dead letter; commit/seek behaviour (commit per message; retry seeks back and stops the partition batch; failed dead-letter not committed; other partitions continue); handler session bound to each event's tenant (real Postgres).
  - `services/rag/tests/integration/test_consumer_raw_documents_db.py` (8, as `svc_rag` under RLS): load + structure; other tenant cannot see the row even by id; consumer indexes; event from another tenant cannot pull the document; missing/empty/blank tenant dead-lettered (blank-tenant bug found and fixed: whitespace tenant was copied into the dead letter); failure retried twice then dead-lettered with type only.
  - `services/entity/tests/integration/test_consumer_tenancy_db.py` (3, as `svc_entity`): pipeline gets the tenant's text and a session bound to that tenant; other tenant's event reads nothing; missing tenant dead-lettered.
  - `services/ingestion/tests/unit/test_event_publishing.py` (4): commit before publish; synchronous publish not awaited; publish failure marks job; valid dead letter without exception message.
  - **Live Kafka** `services/rag/tests/integration/test_kafka_round_trip.py` (throwaway `apache/kafka:3.8.0` on 59092 + Postgres as `svc_rag`): shared producer → consumer thread → indexed for the right tenant; no-tenant and non-JSON messages arrive on `vc.ingestion.deadletter` with the right reasons; group committed all 3 offsets → **1 passed**.
- Full regression (`VCOS_TEST_DATABASE_URL`, `VCOS_TEST_KAFKA_BOOTSTRAP`): shared 87, agent-runtime 44, approval 16, entity 50, eval 57, financial 41, iam 52, ingestion 83, market-intel 17, memo 17, portfolio 22, rag 86, risk 24, screening 24 → **620 passed, 0 failed, 0 skipped**.
- Not covered / follow-ups: entity publishes `EntityResolvedEvent` before its transaction commits (same class of race as SYS-T14 on the entity side; needs an outbox or publish-after-commit); `occurred_at` uses deprecated `datetime.utcnow()`.
- Result: **PASS**. F01 remains **Partial** (T10–T13 open).

### EVAL F01-T10 — 2026-11-15
- Agent: Claude Code (evaluator) · Approver: pending
- Test: `services/portfolio/tests/integration/test_concurrency_isolation.py` — one app instance, engine as `svc_portfolio` with a **3-connection pool** (no overflow), 200 concurrent operations strictly interleaving two tenants: health list, own watchlist, the other tenant's watchlist id, and raw `SELECT tenant_id …` with **no application filter**. Asserts every result belongs to the caller and that the same backend pid served both tenants (pool really shared).
- Mutation check: tenant binding changed to "once per connection, session-wide" → test **failed**; original restored byte-identical → passes.
- Note: first version used a sandbox tenant; after T12 portfolio (correctly) returns 403 to sandboxes, so the test now uses two VC firms and checks status before parsing.
- Result: **PASS**.

### EVAL F01-T11 — 2026-11-15
- Agent: Claude Code (implementer) · Approver: pending
- Changes:
  - `vcos_eraser` role (`shared/db/roles.py`, `provision.py`): SELECT + DELETE on the 31 tenant tables only, no BYPASSRLS; `VCOS_ERASER_DB_PASSWORD` (setup tool, compose, `.env.example`).
  - `services/iam/app/core/erasure.py` `TenantEraser`: Qdrant (filter delete), Neo4j (batched `DETACH DELETE`), Redis (exact `t:{tenant}:emb:<sha256>` keys only — tenant ids may contain `:`), S3 (`tenants/{tenant}/` prefix), then Postgres in one transaction as `vcos_eraser` **bound to the target tenant** (RLS limits every DELETE), FK-safe order from the catalog, then `vc.tenant.erased` event. External stores first; any failure skips Postgres so a retry is possible; unconfigured store → `incomplete`, never `completed`. Counts only.
  - `services/iam/app/api/admin.py` `POST /v1/admin/tenants/{target_tenant_id}/erasure`: role `platform_operator` **and** caller tenant = `PLATFORM_TENANT_ID`; id typed twice; `dry_run` default true; platform tenant protected; audit "requested" (must succeed, else nothing is erased) and outcome written to the platform tenant with a hash of the tenant id. `erasure_wiring.py` builds every store client from env. Keycloak realm gains role `platform_operator`.
  - RAG: `BM25Index.drop_tenant`, `tenant_erasure_consumer.py` (shared consumer, one group per instance), started/stopped in `main.py`.
- Tests: `services/iam/tests/integration/test_tenant_erasure.py` (10) on **real Postgres, Qdrant 1.9.4, Neo4j 5.20, Redis 7** + S3 via moto, every tenant table seeded for both tenants with real FK links (constraints enforced): dry run counts all and deletes nothing; erasure empties target in all five stores while the VC tenant **and two prefix look-alike tenants** (`<t>:x`, `<t>x`) are untouched; idempotent re-run; audit content-free in platform tenant; non-operator / operator of another tenant → 403; mismatch / platform tenant / invalid id → 400; unconfigured store → `incomplete`; store failure → `failed`, Postgres intact, no event. `tests/unit/test_erasure_order.py` (7): FK order, cycle, hash, status rules. `services/rag/tests/unit/test_tenant_erasure_consumer.py` (3). `shared/tests/test_db_roles.py`: eraser has exactly SELECT+DELETE.
- Not covered: S3 against a real S3/MinIO (MinIO is F17-T07); erasure of the Keycloak users of the tenant (identity provider) — follow-up; large-tenant performance.
- Result: **PASS**.

### EVAL F01-T12 — 2026-11-15
- Agent: Claude Code (implementer) · Approver: pending
- Changes: `shared/auth/jwt_policy.py` — `TenantClass`, `tenant_class_of` (only from the verified tenant id, prefix `startup-sandbox:`), strict tenant-id format (`fullmatch`; the first version used `match`+`$`, which accepts a trailing newline — found by the test, fixed), `user_type` and issuing-client consistency (`JWT_STARTUP_CLIENTS`); `shared/auth/middleware.py` `deny_startup_sandbox` (same 403, decided before any lookup, denial logged); guard on portfolio, approval, risk routers and IAM audit/permission routes (login and `/auth/me` stay open).
- Tests: `shared/tests/test_tenant_class.py` (21) incl. **TC-SEC-07** with RS256-signed tokens (forged VC tenant on a startup-client token → 401) and **TC-SEC-02** static check (no route parameter or request body carries `tenant_id`); `test_sandbox_route_guard.py` in portfolio/approval/risk (every route from the OpenAPI schema → 403 `Forbidden`, random ids, DB never requested; VC user not stopped; route list non-empty) and iam (4) — **TC-SEC-03**; real-Postgres suites as each service role: rag **TC-SEC-01** (index stage forced to return both tenants' ids → only own chunks), entity **TC-SEC-05** (graph returns a sandbox neighbour → dropped; sandbox cannot traverse from a VC entity), screening **TC-SEC-06**, memo **TC-SEC-04** (other tenant's memo answers byte-identical to a missing one once the id is masked).
- Not covered: no Keycloak startup client yet (F04) → sandbox users cannot sign in today (fail closed); TC-SEC-10 (quotas) is F06.
- Result: **PASS**.

### EVAL F01-T13 (+ T14 finding 6, SYS-T01 partial) — 2026-11-15
- Agent: Claude Code (evaluator, evidence-auditor) · Approver: pending
- T14 finding 6 closed, plus a new gap: `GET /v1/entities/{id}` loaded mentions through the relationship **without** a tenant filter (another tenant's mention pointing at this entity would be returned when RLS is bypassed). Fixed with a tenant-filtered loader. `services/entity/tests/integration/test_mention_tenancy_db.py` (4) runs each test as `svc_entity` (RLS) **and** as superuser (RLS bypassed → app filter alone); with the fix reverted the app-only variant **failed**, RLS variant passed; restored.
- Lint gate: ruff `E9,F` — 105 findings (101 unused imports) fixed. **The automatic fix removed the workflow-handler imports in `agent-runtime/app/core/workflow_engine.py`, which are looked up via `globals()`; every workflow test failed.** Restored with an explanatory `noqa`; all other dynamic lookups checked (none). Confirmed the fix touched no installed library.
- CI: `tools/ci/run_tests.py` (lint + every suite; `--strict` fails on any skipped test) and `.github/workflows/ci.yml` (Postgres 16, Kafka 3.8, Qdrant 1.9.4, Neo4j 5.20, Redis 7 service containers; DB setup; strict run; migration round trip). **The workflow has not run on GitHub** — the project is not a git repository; SYS-T01 stays Partial until a run URL is recorded.
- Commands (local, same steps as CI): `tools/db/verify_migrations.ps1 -KeepContainer` → **10/10 PASS**; `tools/db/setup_database.py` → exit 0 (15 roles, ownership → `vcos_owner`); `tools/ci/run_tests.py --strict` with all store URLs → **lint ok; shared 109, agent-runtime 44, approval 18, entity 56, eval 57, financial 41, iam 73, ingestion 83, market-intel 17, memo 21, portfolio 25, rag 92, risk 26, screening 26 → 688 passed, 0 failed, 0 skipped**.
- `docs/GAP_ANALYSIS.md` §A11 / A11a / E3 updated with dated notes and evidence.
- ANTHROPIC_API_KEY: these runs used the owner's real key from `.env` (owner instruction). All model calls in the suites are mocked; whether any un-mocked call reached the API was **not** measured `[UNVERIFIED]` — the Anthropic console usage would show it.
- Result: **Partial** (CI not yet run on GitHub). Feature **F01: Partial** — every task is Done except T13's CI run; remaining limits are listed in GAP_ANALYSIS A11a.

### Follow-ups found during F01-T07
- `iss` (issuer) is not checked. Keycloak's issuer is its browser-facing URL (e.g. `http://localhost:8080/realms/vc-os`) while services reach it as `http://keycloak:8080`, so issuer checking needs its own `KEYCLOAK_ISSUER` setting — add as a requirement when F01 is next revised.
