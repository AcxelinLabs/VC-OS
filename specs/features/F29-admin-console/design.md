# F29 Multi-Tenant Administration Console — Design

**Status:** Draft v0.1 (2026-11-20).

## 1. Components
| Component | Where | Notes |
|---|---|---|
| Tenant registry | IAM table `platform_tenants` | Rows are owned by the **platform tenant** (`tenant_id = PLATFORM_TENANT_ID`, column `subject_tenant_id`). Platform sessions are bound to the platform tenant, so RLS shows them the whole registry and no tenant session can see it. Metadata only. |
| Tenant settings | IAM table `tenant_settings` (one row per tenant, `tenant_id` = that tenant, RLS) | ai_policy, retention_days, web_research_enabled, monthly_budget_usd, version, updated_by. Changes publish `vc.tenant.settings_changed` (content-free). |
| Suspension check | `shared/auth` dependency | Reads the tenant's status from a short-TTL cache filled from IAM `GET /v1/tenant/status` (no cross-tenant read). |
| User management | IAM `KeycloakAdmin` (Keycloak Admin REST, client-credentials client `vcos-iam-admin`, realm-management roles view-users/query-users/manage-users) | Every mutation first loads the target user and compares its `tenant_id` attribute with the caller's tenant (404 if different). |
| Notifications | IAM table `notifications` (RLS) + consumer of `vc.notification.requested` | recipient_sub or recipient_role; title from a fixed template per kind; link to an in-app page; `read_at`. |
| Budget alerts | eval usage consumer | Keeps `tenant_budgets` (eval, RLS) from `vc.tenant.settings_changed`; after storing a usage record, sums month-to-date cost; on first crossing of 80 % / 100 % records `budget_alerts` (unique tenant+month+threshold) and publishes `vc.notification.requested` to role admin. |
| Platform cost | eval table `platform_usage_records` | Content-free mirror of each usage record owned by the platform tenant (`subject_tenant_id`), written idempotently (id = event id) by the same consumer; platform weekly report groups by subject tenant. Erased with the tenant (erasure deletes mirror rows by subject). |
| UI | `frontend/src/app/{admin,platform}`, header notification bell, `/notifications` | Role-gated pages; services enforce roles independently. |

## 2. Roles
- `platform_admin` (platform tenant): registry read/write, platform cost.
- `platform_viewer` (platform tenant): registry + platform cost read.
- Tenant `admin`: users, settings, usage, notifications of own tenant.
- Others: own notifications only.

## 3. Threat model (tenancy, PII, injection)
- Cross-tenant user management: target tenant always read from Keycloak; tests attempt it with a real user of another tenant.
- Platform views: registry + cost numbers only; no endpoint returns tenant content.
- Notifications carry fixed template titles + ids/links; no document/model text; free text from events is not accepted.
- Temporary passwords are generated server-side, returned once, never logged, and must be changed on first login.
- Keycloak admin client secret only in `.env` (`KEYCLOAK_ADMIN_CLIENT_SECRET`); the local dev realm defines a dev-only value.

## 4. Settings enforcement (added 2026-11-20)
- **Tenant settings read**: `shared/tenancy/settings.py` reads the tenant's row (AI policy, web research, retention) in the caller's tenant session (declared grant), cached 60 s; on a read error: `self_hosted_only` and web research **off** (fail closed). `get_guard` puts both values on the `GuardContext`.
- **Web research (NR-15)**: `WebSearch.search(..., usage=ctx)` returns `unavailable:disabled` without any request when `ctx.web_research_enabled` is false. Risk adverse-event screening maps it to 409 with the reason; market analysis records it as the web status.
- **Retention (NR-16)**:
  - `retention_schedules` (ingestion, rows owned by the platform tenant, `subject_tenant_id`) is kept from `vc.tenant.settings_changed`; erased with the tenant.
  - The ingestion retention job (background task, interval `RETENTION_INTERVAL_SECONDS`, default 3600) reads the schedule in a platform session, then per tenant (tenant session, RLS) selects documents older than the cutoff (batch 200). Per document: delete the stored file, publish `vc.document.deleted` (tenant, document id, reason `retention`), delete the row; a publish failure rolls the row back so the next run retries.
  - rag consumer (one group per instance, idempotent): chunks, Qdrant points, BM25 entries of this instance, embedding-cache keys of the chunk texts. entity consumer: mentions of the document, then canonical entities without mentions and their Neo4j nodes.
  - Memos and other work products keep their text; a citation to a removed document resolves to nothing (shown as source unavailable).

