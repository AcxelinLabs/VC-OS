# F17 Local Docker Deployment Verification — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P0

## Problem
The local Docker stack was fixed and documented on 2026-07-15 (missing frontend Dockerfile, undefined network, missing Keycloak client, routing) and corrected on 2026-11-14 (Ollama must be core; unverified cheap-tier model id) [doc: docs/deployment/ARCHITECTURE_CHANGES.md], but has **never been run end to end** — the authoring environment had no Docker daemon [doc: docs/testing/TEST_RESULTS.md §1].

## In scope
Run `make dev` on a clean high-end laptop; pull Ollama models; execute the smoke checklist [doc: docs/deployment/DEPLOYMENT_PLAN.md §7]; measure real resource use against the budget [doc: docs/deployment/SOLUTION_DESIGN.md §3]; fix and document every deviation; seed synthetic data only.

## Out of scope
Production hardening; cloud deployment (F18).

## Acceptance gate (G5)
Every smoke step passes with recorded output; measured resources recorded; docs updated with actual results.
