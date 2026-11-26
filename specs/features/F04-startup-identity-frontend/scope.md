# F04 Startup Identity and Startup Frontend — Scope

**Status:** v0.2 (2026-11-23) · **Phase:** P2

## Problem
VC-OS has one identity boundary (Keycloak realm `vc-os` with roles admin/partner/analyst/viewer [code: infrastructure/keycloak/realm-export.json]) and one VC-firm frontend; there is no founder sign-up, no startup tenant, no `user_type`/persona in tokens, and no founder-facing pages [doc: docs/GAP_ANALYSIS.md §B1–B3]. In development builds the existing frontend skips Keycloak and injects a mock user with admin, partner and analyst roles [code: frontend/src/lib/auth.tsx:41-51].

## In scope
1. Startup identity: self-service sign-up with email verification; startup tenant created as `startup-sandbox:<uuid>` (F01-NR-10/11); persona claim `tenant_class=startup`; startup roles (`startup_owner`, `startup_member` — proposal).
2. Startup frontend: sign-up/login, deck upload, scorecard/feedback, improvement memo (F05), score history (F03-NR-10), plan and quota (F06), practice mode entry (F15, Pro only).
3. Persona and plan passed to F19 routing context; VC routes denied (F01-NR-11).
4. Terms/data-processing consent capture; account deletion → tenant erasure (F01-NR-13).

## Out of scope
Billing (F06); sharing startup data with VCs (SYS-D-02); mobile apps.

## Decisions needed
Decided 2026-11-23 (owner): **same realm `vc-os`, separate client `vc-os-startup`**; **route group in `frontend/`**; uploads PDF/PPTX/DOCX/XLSX ≤ 25 MB; e-mail verification + rate limits, no CAPTCHA. Decided later on 2026-11-23: terms of use approved as drafted; **ClamAV virus scan of all uploads** (VC firms and founders).

## Acceptance gate (G5)
TC-E2E-02 [doc: docs/testing/TEST_CASES.md §4]; TC-SEC-02/03/04/07; no dev mock user in production builds.
