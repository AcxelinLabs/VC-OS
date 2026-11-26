# F29 Multi-Tenant Administration Console — Requirements

**Status:** Draft v0.1 (2026-11-20) · **Gate:** G1 pending · decisions D1–D6 in `scope.md`.
Reserved platform tenant: the existing `PLATFORM_TENANT_ID` (default `vcos-platform`, `services/iam/app/api/admin.py`). Tenant erasure keeps its own role `platform_operator`.

## 1. Previous requirements (as built)
| ID | Previous requirement | Status | Evidence |
|---|---|---|---|
| F29-PR-01 | Platform operator can erase a tenant | Implemented (F01-T11) | `services/iam/app/api/admin.py`, `services/iam/tests/integration/test_tenant_erasure.py` |
| F29-PR-02 | Roles from Keycloak gate routes | Implemented | `shared/auth/middleware.py` `require_roles` |
| F29-PR-03 | Tenant admins see weekly AI cost | Partial (F19-T14) | eval `/v1/usage/weekly`, `frontend/src/app/usage/page.tsx` |
| F29-PR-04 | Reviewers notified of new review items | Not built (log line only) | `services/approval/app/core/notification_service.py` |

## 2. New requirements (EARS)
| ID | Requirement | Acceptance criterion |
|---|---|---|
| F29-NR-01 | THE SYSTEM SHALL keep a tenant registry {tenant id, display name, tenant class vc_firm/startup, plan label, status active/suspended, created at/by}, readable and writable only by `platform_admin` (read: also `platform_viewer`) of the platform tenant. | API tests per role (403 otherwise); real Postgres under RLS |
| F29-NR-02 | WHEN a platform admin creates a tenant, THE SYSTEM SHALL create its registry entry, default settings and a first tenant-admin user (Keycloak), and audit it. | Real Keycloak + Postgres test |
| F29-NR-03 | WHEN a platform admin suspends a tenant, THE SYSTEM SHALL disable that tenant's users in Keycloak and end their sessions (sign-in refused; access tokens already issued lapse within the realm's access-token lifespan); reactivation SHALL re-enable only the users the suspension disabled. *(Revised 2026-11-20 from a per-request 403 check: avoids every service calling IAM per request.)* | Real Keycloak test: suspended user cannot obtain a token; reactivation restores exactly the suspended set |
| F29-NR-04 | THE SYSTEM SHALL let a tenant admin list, create (temporary password, change on first login), change role, disable/enable and remove users **of their own tenant only**; the target's tenant SHALL be read from Keycloak, never from the request. | Real Keycloak tests incl. a cross-tenant attempt → 404/403 |
| F29-NR-05 | IF a change would leave a tenant without an enabled admin, THEN THE SYSTEM SHALL refuse it (409 `LAST_ADMIN`). | Test |
| F29-NR-06 | Roles assignable by a tenant admin SHALL be limited to the tenant-role set {admin, partner, analyst, viewer} (startup tenants: {admin, viewer}); platform roles SHALL never be assignable through tenant endpoints. | Test |
| F29-NR-07 | THE SYSTEM SHALL keep per-tenant settings {AI policy default/self_hosted_only, data-retention days, web research on/off, monthly AI budget USD}, versioned and audited; the AI policy SHALL feed the F19 routing context. | Settings API tests; a real guarded call refused under `self_hosted_only` |
| F29-NR-08 | THE SYSTEM SHALL store in-app notifications per tenant {recipient user or role, kind, title, link, created, read} with no document/model content, and SHALL show each user only their own and their roles' notifications in their tenant. | Real Postgres/RLS tests; UI tests |
| F29-NR-09 | WHEN any service requests a notification (event `vc.notification.requested`), THE SYSTEM SHALL create it for the addressed users/roles of that tenant; events without a tenant SHALL be dead-lettered. | Real Kafka test |
| F29-NR-10 | WHEN a review item is created (guard review, quarantine), THE SYSTEM SHALL notify the item's assigned roles. | Real Kafka e2e |
| F29-NR-11 | WHEN a tenant's month-to-date AI cost first reaches 80 % and 100 % of its monthly budget, THE SYSTEM SHALL notify that tenant's admins once per threshold per month (soft alert, no stop — D5) and count it in a metric without tenant labels. | Usage-record driven test |
| F29-NR-12 | THE SYSTEM SHALL give platform admins/viewers per-tenant weekly cost totals for all tenants (no tenant content), and CSV export. | Real Postgres test; tenant admins get 403 |
| F29-NR-13 | THE SYSTEM SHALL provide consoles: platform (`/platform`), tenant admin (`/admin`: users, settings), notification centre for every user, with loading/empty/error/permission-denied states. | Vitest + Playwright on the real stack |
| F29-NR-14 | THE SYSTEM SHALL record admin actions content-free in the audit log, expose metrics (admin actions, Keycloak admin failures, notifications created, budget alerts) and alert on Keycloak admin failures. | Audit tests; promtool; real Prometheus firing |
| F29-NR-15 | WHERE a tenant has turned web research off, THE SYSTEM SHALL send no web search for that tenant (no provider call, no cost record) and SHALL report the status `unavailable:disabled`: market analysis records it; adverse-event screening is refused with a message naming the setting (never reported as "no adverse events"). IF the setting cannot be read, web research SHALL be treated as off. *(Added 2026-11-20, owner request.)* | Real search client with the switch off makes no request; risk API 409 with the reason; market status recorded; settings read failure → off |
| F29-NR-16 | WHERE a tenant has a retention period of N days, THE SYSTEM SHALL at least daily delete every ingested document whose ingestion time is older than N days, together with its stored file, parsed text, chunks, vectors, keyword-index entries, embedding-cache entries and entity mentions (and canonical entities, with their graph nodes, left without mentions). Work products (memos, scores, risk assessments, financial snapshots) SHALL be kept. Deletions SHALL be idempotent, content-free in logs and metrics, and a failed run SHALL raise an alert. *(Added 2026-11-20, owner request.)* | Real Postgres + S3-compatible store + Kafka + Qdrant + Redis + Neo4j tests: old document gone everywhere, newer document and other tenants untouched; alert verified |

