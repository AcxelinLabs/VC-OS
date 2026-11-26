# F01 Tenant Isolation — Requirements

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G1 not yet approved

## 1. Previous requirements

| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F01-PR-01 | Every row carries `tenant_id` | [doc: docs/AWS_DEPLOYMENT.md §5] | Implemented for `TenantAwareBase` subclasses | [code: shared/models/base.py:30]; coverage of all tables `[UNVERIFIED]` (F01-T01) |
| F01-PR-02 | Postgres RLS policies enforce isolation | AWS_DEPLOYMENT §4–5; [doc: docs/CUSTOMER_PRESENTATION.md Slide 4 #12, Appendix B] | Not implemented | [doc: docs/GAP_ANALYSIS.md §A11] |
| F01-PR-03 | `SET LOCAL app.current_tenant` at request start | AWS_DEPLOYMENT §5 | Not implemented | [code: shared/db/session.py:26-34] |
| F01-PR-04 | Startup tenants namespaced `startup-sandbox:<id>` | AWS_DEPLOYMENT §6 | Not implemented | [doc: docs/GAP_ANALYSIS.md §B3] |
| F01-PR-05 | VC-firm RAG queries exclude `startup-sandbox:%` | AWS_DEPLOYMENT §7 | Not implemented | §B3 |
| F01-PR-06 | Startup users get 403 on portfolio, approvals, memos (others'), risk, other startups' financials, iam | AWS_DEPLOYMENT §7 | Not implemented (no `user_type`) | §B3 |
| F01-PR-07 | Storage isolation by tenant prefix | AWS_DEPLOYMENT §5; Appendix B | `[UNVERIFIED]` | F01-T01 |
| F01-PR-08 | Tenant-scoped Qdrant and Neo4j access | Slide 4 #3, #2 | Implemented | [doc: docs/GAP_ANALYSIS.md §A7, §A8] |
| F01-PR-09 | GDPR erasure via tenant-prefix delete + row purge | Appendix B | `[UNVERIFIED]` | F01-T11 |

## 2. New requirements

| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F01-NR-01 | WHEN a request is authenticated, THE SYSTEM SHALL bind the token's tenant to the DB transaction (`set_config('app.current_tenant', :tid, true)`, parameterised) before the first query. | Integration test: `current_setting('app.current_tenant')` equals token tenant inside a handler |
| F01-NR-02 | THE SYSTEM SHALL enable and FORCE row-level security on every table with a `tenant_id` column, using policy `tenant_id = current_setting('app.current_tenant', true)` for SELECT, INSERT, UPDATE, DELETE. | Migration test per service; catalog query shows `relrowsecurity` and `relforcerowsecurity` true for all tenant tables |
| F01-NR-03 | IF no tenant is bound, THEN queries on tenant tables SHALL return zero rows and writes SHALL fail. | Test with unbound session: 0 rows, insert raises |
| F01-NR-04 | THE SYSTEM SHALL connect services to Postgres with roles that are not superusers and lack `BYPASSRLS`. | Startup check fails the service if `rolsuper` or `rolbypassrls` is true |
| F01-NR-05 | WHEN validating a JWT, THE SYSTEM SHALL verify the audience against a configured allow-list, and SHALL accept the tenant only from the `tenant_id` claim unless an explicit `ALLOW_ORG_ID_TENANT=true` setting is present. | Tests: wrong `aud` → 401; token with only `org_id` → 401 by default |
| F01-NR-06 | WHEN a JWT's key id is not in the cached JWKS, THE SYSTEM SHALL refresh the JWKS once (rate-limited) before rejecting. | Test with rotated key |
| F01-NR-07 | Authentication error responses SHALL NOT include raw exception text or any tenant identifier. | Test asserts generic 401 body |
| F01-NR-08 | WHEN a Kafka consumer handles an event, THE SYSTEM SHALL bind the event's `tenant_id` to the session and SHALL dead-letter events without one. | Consumer tests for entity and rag consumers |
| F01-NR-09 | THE SYSTEM SHALL prefix tenant-derived cache keys with the tenant id (`t:{tenant}:emb:{sha256}`). | Unit test of key function; two tenants embedding identical text produce distinct keys |
| F01-NR-10 | WHEN the request tenant is a VC firm, THE SYSTEM SHALL exclude all `startup-sandbox:*` data from RAG, entity graph and screening results. | TC-SEC-01, 05, 06 |
| F01-NR-11 | WHEN the request tenant is a startup sandbox, THE SYSTEM SHALL deny the routes listed in F01-PR-06 with 403 and SHALL NOT reveal resource existence. | TC-SEC-03, 04 |
| F01-NR-12 | THE SYSTEM SHALL log tenant id, user subject, route and decision for every authorization denial, without request bodies or PII. | Log assertion test |
| F01-NR-13 | WHEN a tenant erasure is requested by an authorised platform operator, THE SYSTEM SHALL delete that tenant's rows, vectors, graph nodes, cache keys and stored files, and record a content-free audit entry. | TC-SEC-08 |
| F01-NR-14 | Concurrent requests from different tenants on the same service instance SHALL never observe each other's tenant context. | TC-SEC-09 under load |

## 3. Open items
- `[DECISION NEEDED]` Whether any operator break-glass path may bypass RLS, and its approval and audit rules.
- `[UNVERIFIED]` Exact list of tenant tables per service (F01-T01 produces it).
