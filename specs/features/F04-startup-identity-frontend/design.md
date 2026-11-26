# F04 Startup Identity and Frontend — Design

**Status:** v0.2 (2026-11-23) · supersedes Draft v0.1. Owner decisions (2026-11-23): **same realm, separate client**; **route group in the current frontend**; uploads **PDF, PPTX, DOCX, XLSX ≤ 25 MB**; **e-mail verification + rate limits**, no CAPTCHA (Mailpit as the real local SMTP server; SMTP/SES credentials requested before deployment).

## 1. Components
| Component | Design |
|---|---|
| Identity | Realm `vc-os` (existing), new public client **`vc-os-startup`** (PKCE, redirect URIs `/startup/*` only). Realm `registrationAllowed=true`, `verifyEmail=true`, brute-force detection on, SMTP → Mailpit locally. Users created by seed or by admins (F29) are marked `emailVerified=true`, so only self-registered founders verify. The `tenant_id` user-profile attribute stays admin-only (F29), so no registration form can set it. |
| Fail-closed sign-up | Because registration is realm-wide (owner choice), a newly registered account has **no workspace** (no `tenant_id`), and every service rejects its tokens (`missing_tenant`). Existing rule [code: shared/auth/jwt_policy.py:101-111]: a token from the startup client must carry a `startup-sandbox:` tenant, and a sandbox tenant must come from the startup client. So founder tokens never work on the VC side and VC tokens never work on the startup side. |
| Onboarding | IAM `POST /v1/startup/onboard` is the only route that accepts a workspace-less token, and only if `azp == vc-os-startup` and `email_verified == true`. It needs the founder's acceptance of terms + data notice (version), and an optional company name. It creates tenant `startup-sandbox:<uuid>` in the platform registry (F29), sets the user's `tenant_id` and the startup role `admin` through the Keycloak Admin API (service account, F29), and records consent. It is idempotent: a user who already has a workspace gets 409. Rate-limited per user and per hashed client IP. The client then refreshes its token. |
| Persona / class | `CurrentUser.tenant_class` derived from the tenant id (exists); VC-only services deny startup tenants (`deny_startup_sandbox`, F01-T12) |
| Consent | `consent_records` (IAM; tenant-scoped, RLS): user id, document kind, version, accepted_at. Readable by ingestion through a declared grant (like `TENANT_SETTINGS_READERS`) for the upload gate |
| Upload limits (startup tenants) | presign allows only `.pdf .pptx .docx .xlsx`; confirm refuses objects > 25 MB (HEAD size) and refuses uploads without consent; 415/413/403 with plain messages |
| Startup frontend | route group `frontend/src/app/startup/*`. Keycloak client chosen by path (`/startup` → `vc-os-startup`, else `vc-os-frontend`); sign-up via `kc.register()`. Pages with a backend now: `/startup` (home), `/startup/onboarding`, `/startup/documents` (upload + versions, F30-T14), `/startup/team`, `/startup/settings` (incl. delete workspace). Feedback, history, plan and practice pages are added with F05/F03/F06/F15, not as placeholders. VC navigation is hidden for founders, and founder navigation for VC users. Authorization stays server-side. |
| Account deletion | startup admin: `POST /v1/startup/workspace/delete` (typed confirmation) → existing tenant erasure (F01-T11) + Keycloak users removed + confirmation e-mail (Mailpit locally) |
| Routing context (F19) | `persona=startup`, role and plan from the verified token into `GuardContext` (exists for persona) |

## 2. Threat model
| Threat | Mitigation |
|---|---|
| Anyone can register in the shared realm | a new account has no workspace → every service rejects it; only `vc-os-startup` + verified e-mail can onboard, and only into a **new** startup workspace |
| Founder escalates to VC routes or data | client/tenant-class rule, `deny_startup_sandbox`, RLS, R-TEN-07 |
| Registration sets its own `tenant_id` | user-profile attribute admin-only (F29); tested against the real Keycloak |
| Bot sign-ups burning model budget | e-mail verification, onboarding rate limits, Keycloak brute-force detection, plan quota (F06) |
| Dev mock auth shipped | removed 2026-11-19 [code: frontend/src/lib/auth.tsx:1-10]; CI check (NR-06) |
| Malicious files | type/size limits; all F02 ingestion scans; **virus scan of every upload (VC firms and founders) with ClamAV** before the file is stored or parsed — infected → refused and deleted; no verdict → refused (fail closed). Owner decision 2026-11-23 (supersedes `[DECISION NEEDED]`); `services/ingestion/app/core/antivirus.py` |

## 3. Traceability
NR-01, NR-02, NR-11, NR-12 → T02 · NR-03, NR-04 → T03 · NR-05 → T04 · NR-06 → T05 · NR-07 → T06 · NR-08 → T07 · NR-09, NR-10 → T08 · UI → T09 · E2E → T10
