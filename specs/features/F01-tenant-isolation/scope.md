# F01 Tenant Isolation — Scope

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G0 not yet approved · **Phase:** P0

## Problem
Tenant isolation today depends on every query remembering `.where(Model.tenant_id == user.tenant_id)` [doc: docs/GAP_ANALYSIS.md §A11]. There is no database enforcement, the DB session carries no tenant context [code: shared/db/session.py:26-34], services log in as the Postgres superuser `vcosadmin` [code: .env.example:33] (superusers bypass RLS even once it exists), and JWT audience is not verified [code: shared/auth/middleware.py:45].

## In scope
1. Tenant-bound DB session dependency in `shared/db` and its adoption by all 13 services.
2. Postgres RLS on every `TenantAwareBase` table [code: shared/models/base.py:14-30], forced, fail-closed.
3. Non-superuser application DB role(s) without `BYPASSRLS`; migrations run as owner role.
4. JWT hardening in `shared/auth/middleware.py`: audience allow-list, explicit tenant-claim policy (no silent `org_id` fallback), JWKS refresh on unknown key id, no raw exception text in 401 responses [code: shared/auth/middleware.py:45, 51, 60, 16-26].
5. Kafka consumers bind tenant from the event envelope [code: shared/events/schemas.py:10]; reject events without it.
6. Store scoping: Redis embedding-cache key tenant prefix [code: services/rag/app/core/embedder.py:16-19]; isolation tests for Qdrant and Neo4j filters that already exist.
7. `startup-sandbox:<id>` tenant namespace and exclusion of sandbox data from VC-firm queries (rules only; startup sign-up itself is F04).
8. Cross-tenant adversarial test suite TC-SEC-01…10 [doc: docs/testing/TEST_CASES.md §3] adapted to the as-built stack.
9. Tenant data erasure path (GDPR) — verify what exists, specify the gap [UNVERIFIED].

## Out of scope
Silo (dedicated DB per tenant); AWS IAM session policies for S3; Cognito; consented sharing of startup data with VCs (`[DECISION NEEDED]` SYS-D-02); startup sign-up UI (F04).

## Tenant boundary
As `specs/system/scope.md` §4. Platform-operator access (migrations, support) uses a separate owner role and is audit-logged.

## Acceptance gate (G5)
All F01-NR acceptance criteria in `requirements.md` pass in CI, including the "RLS with application filter removed" test for every service with tenant tables.
