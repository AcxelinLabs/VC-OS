# F06 Free-Tier Quota and Billing Hook — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P2

## Problem
The startup tier is planned as Free (3 deck reviews/month), Pro ($49/month) and Launch ($199 one-time) [doc: docs/CUSTOMER_PRESENTATION.md Slide 14], with a paywall after 3 free analyses [doc: docs/AWS_DEPLOYMENT.md §7]. No quota or billing code exists [doc: docs/GAP_ANALYSIS.md §B5]. Slide 12 says the approval service "has metered endpoints" — not found in the audit `[UNVERIFIED]`.

## In scope
Entitlements per plan; monthly quota counters per startup tenant; enforcement before work starts; plan tier feeding F19; billing-provider integration via hosted checkout and signed webhooks (provider choice is a decision); entitlement audit.

## Out of scope
Price setting; VC-firm seat billing; storing card data (never — provider-hosted checkout only).

## Acceptance gate (G5)
Quota tests incl. concurrency; TC-SEC-10 bypass test [doc: docs/testing/TEST_CASES.md §3]; webhook signature + idempotency tests.
