# F04 Startup Identity and Frontend — Requirements

**Status:** v0.2 (2026-11-23) · owner decisions recorded in design.md; NR-09 limits set; NR-11/NR-12 added

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F04-PR-01 | Separate startup user pool with `startup_id`, `company_name`, `stage`; open sign-up, email verification | [doc: docs/AWS_DEPLOYMENT.md §6] | Not implemented | [doc: docs/GAP_ANALYSIS.md §B2] |
| F04-PR-02 | Startup app at `startups.vc-os.io` with reduced UI | AWS_DEPLOYMENT §7; [doc: docs/CUSTOMER_PRESENTATION.md Slide 12] (2 weeks) | Not implemented | §B1 |
| F04-PR-03 | Second identity pool + JWT branching | Slide 12 (3 days) | Not implemented | §B3 |
| F04-PR-04 | Allowed startup routes: upload, analyze, feedback, scorecard; all VC routes 403 | AWS_DEPLOYMENT §7 | Not implemented | §B3 |
| F04-PR-05 | Existing frontend authenticates with keycloak-js | — | Implemented (production mode); dev mode uses a mock user | [code: frontend/src/lib/auth.tsx:31-33, 41-51] |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F04-NR-01 | WHEN a founder signs up, THE SYSTEM SHALL require email verification before any upload. | E2E test |
| F04-NR-02 | WHEN a founder with a verified e-mail completes onboarding through the startup client, THE SYSTEM SHALL create a new tenant `startup-sandbox:<uuid>`, make the founder its admin, and issue tokens whose `tenant_id` is that tenant (class derived from it). | Token claim test against real Keycloak |
| F04-NR-03 | THE SYSTEM SHALL derive persona and permissions only from server-verified token claims; the startup frontend SHALL NOT be trusted for authorization. | API tests with tampered client state |
| F04-NR-04 | WHEN a startup user calls a VC-only route, THE SYSTEM SHALL return 403 without revealing whether the resource exists. | TC-SEC-03, 04 |
| F04-NR-05 | THE SYSTEM SHALL pass `persona=startup`, role and `plan_tier` into the F19 routing context for every model request. | Routing context test |
| F04-NR-06 | Production builds of any VC-OS frontend SHALL NOT contain the development mock-user path. | CI build check |
| F04-NR-07 | THE SYSTEM SHALL record the founder's acceptance of terms and data-processing notice (version, timestamp) before first upload. | Consent record test |
| F04-NR-08 | WHEN a founder deletes the account, THE SYSTEM SHALL erase the sandbox tenant's data via F01-NR-13 and confirm by email. | TC-SEC-08 for sandbox |
| F04-NR-09 | WHERE the tenant is a startup workspace, THE SYSTEM SHALL accept only PDF, PPTX, DOCX and XLSX uploads of at most 25 MB (owner decision 2026-11-23). | Upload validation tests (415, 413) |
| F04-NR-10 | THE SYSTEM SHALL rate-limit sign-up and login attempts per IP and per email. | Rate-limit tests |
| F04-NR-11 | IF an account has no workspace, THEN THE SYSTEM SHALL reject its tokens on every route except onboarding, and onboarding SHALL accept only tokens issued to the startup client with a verified e-mail, creating only a new startup workspace. | Real-Keycloak tests: unverified 403, VC client 403, existing workspace 409, every other route 401 |
| F04-NR-12 | THE SYSTEM SHALL rate-limit onboarding per user and per hashed client address, and Keycloak SHALL lock accounts after repeated failed logins. | Rate-limit test; realm setting test |
