# F29 Multi-Tenant Administration Console — Scope

**Status:** Draft v0.2 (2026-11-20) · **Gate:** G0 — owner decisions recorded below · **Phase:** P1

## Owner decisions (2026-11-20)
- **D1** Platform admins: realm roles `platform_admin` / `platform_viewer`, valid only for the reserved tenant `platform`, MFA required.
- **D2** User management in the VC-OS UI through the Keycloak Admin REST API, with a restricted service-account client (local dev: created in the dev realm; other environments: client secret from the owner).
- **D3** Platform admins see tenant metadata and cost totals only, never tenant content (stated as the default in the decision question; not objected to).
- **D4** Notifications: in-app now; e-mail digest later, when SMTP/SES credentials are provided.
- **D5** Budgets: soft alerts only (80 % and 100 % of the monthly budget to tenant admins; platform admins see over-budget tenants); no hard stop.
- **D6** Tenant registry, settings, notifications and budgets live in the IAM service (recommendation adopted; not separately asked).

## Problem
Owner requirement (2026-11-19): "GUI and functionality for this multi tenant saas platform admin/users, startup tenant admin/users, VC admin/users with settings, notifications including cost management should be there."

What exists today (verified in code, 2026-11-20):
- Roles `admin`, `partner`, `analyst`, `viewer` come from Keycloak tokens; `require_roles()` gates routes (`shared/auth/middleware.py`). Users and roles are created only in the Keycloak realm file or its console — there is **no** VC-OS user-management API or UI.
- IAM service: `/auth/token`, `/auth/me`, `/permissions/check`, `/audit/logs`, tenant erasure (`services/iam/app/api/`). No tenant registry, no tenant settings, no invitations.
- Per-tenant weekly AI cost: eval `GET /v1/usage/weekly` + admin Usage page + dashboard card (F19-NR-20, Partial — no real paid-API run yet).
- Notifications: `services/approval/app/core/notification_service.py` only logs ("Placeholder"). Operator alerts go to Prometheus/Grafana (owner decision 2026-11-18).
- No platform-operator (SaaS) role or console; no cross-tenant view of any kind.
- Startup tenants exist only as `startup-sandbox:*` tenant ids (F01); startup sign-up/identity is F04 (Not built).

## Personas
| Persona | Scope of authority |
|---|---|
| Platform admin (SaaS operator) | All tenants' **metadata** only: tenant list/status, plan, user counts, cost totals, policy defaults. Never tenant content (documents, memos, scores) — SYS guardrails, no PII/PHI of a tenant to anyone outside it. |
| Platform user (support/ops, read-only) | Tenant metadata and cost totals, read-only. |
| VC-firm admin | Own tenant: users and roles, invitations, tenant settings (AI policy, data retention), notifications, cost and budgets. |
| VC-firm users (partner/analyst/viewer) | Own profile and notification preferences; their in-app notifications. |
| Startup-tenant admin | Own startup workspace: users, settings allowed for startups, notifications, usage. |
| Startup-tenant users | Own profile, notifications. |

## In scope
1. **Tenant registry** (platform): create/suspend/reactivate tenants, tenant class (vc_firm / startup), plan label, status — with audit.
2. **User & role management** per tenant: list users, invite (email link), change role, disable/enable, remove — through the Keycloak Admin REST API with a least-privilege service account; tenant admins confined to their tenant; last-admin protection.
3. **Tenant settings**: AI policy (`default` / `self_hosted_only`, feeding the F19 `tenant_ai_policy`), data-retention period, allowed web research on/off, notification defaults. Versioned, audited.
4. **Notifications**: in-app notification centre (bell + list + read/unread) per user; events: approval items assigned, document quarantined, weekly cost report ready, budget threshold reached, role changed, invitation accepted. Delivery channel(s) beyond in-app = decision D4.
5. **Cost management**: tenant admin — weekly cost (exists), monthly view, budgets with thresholds and alerts (D5); platform admin — all tenants' cost totals per week, top tenants, export CSV.
6. **Consoles (UI)**: Platform console (`/platform/...`, platform roles only), Tenant admin console (`/admin/...` users, settings, notifications, usage), user Settings (profile, notification preferences). Loading / empty / error / permission-denied states; Vitest + Playwright on the real stack.
7. Observability: metrics (admin actions by type, invitation outcomes, notification delivery), content-free audit records, alerts (failed Keycloak admin calls, notification delivery failures, budget exceeded).

## Out of scope
Billing/payment collection (F06); startup self sign-up and startup identity (F04); SSO federation per tenant (SAML/OIDC brokering); break-glass access to tenant content; e-mail marketing.

## Dependencies
F01 (tenancy, RLS), F19 (usage records, AI policy input), F04 (startup tenants — console works with existing `startup-sandbox:*` tenants until F04), F06 (plans/budgets), F08 (audit trail / notifications — F29 builds the in-app notification store that F08 can extend).

## Owner decisions needed before G0
| ID | Decision | Options (recommendation first) |
|---|---|---|
| D1 | Platform-admin identity | (a) realm roles `platform_admin` / `platform_viewer` valid only for the reserved tenant `platform`, MFA required (recommended); (b) separate Keycloak realm for operators |
| D2 | How users are managed | (a) VC-OS IAM service calls the Keycloak Admin REST API with a confidential service-account client restricted to user/role management (needs a client secret per environment — **credential to be provided by the owner for non-local environments**) (recommended); (b) admins use the Keycloak console directly (no VC-OS UI) |
| D3 | What platform admins may see | (a) metadata + cost totals only, no tenant content (recommended); (b) also per-user activity counts |
| D4 | Notification channels for tenant users | (a) in-app now, e-mail digest later when an SMTP/SES credential is provided (recommended); (b) in-app + e-mail now (needs SMTP/SES credentials now); (c) also Slack/Teams webhooks per tenant |
| D5 | Budgets | (a) per-tenant monthly budget with soft alerts at 80 % / 100 % to tenant admins, no hard stop (recommended); (b) soft alerts + optional hard cap enforced by the F19 gateway (DENY `BUDGET_EXCEEDED`) |
| D6 | Where tenant registry + settings live | (a) IAM service (owns identity already; new tables with RLS, platform reads via a dedicated role) (recommended); (b) new `admin` service |

## Acceptance gate (G5)
Per persona: allowed actions succeed and every other action returns 403 (API) / permission-denied state (UI); a tenant admin can never list, invite or change users of another tenant (real Keycloak + real Postgres tests); platform views contain no tenant content; settings changes reach the gateway (`self_hosted_only` refuses API models in a real call); notifications created by real events (Kafka) and shown in the UI; budget alert fires on real usage records; Playwright on the real stack for each console; alerts verified in a real Prometheus.
