# F19 Model Gateway and Persona/Permission-Aware Routing — Scope

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G0 not yet approved · **Phase:** P0

## Problem
Model choice today depends only on task type: three Ollama tasks go to llama3.2 (or the cheap Claude model), two "Opus" tasks to `claude-opus-4-6`, everything else to `claude-sonnet-4-6` [code: shared/llm/client.py:24-25, 52-59]. Who is asking (VC partner, analyst, viewer, startup founder), what they are allowed to do, the tenant's plan and AI policy, and how sensitive the data is play no part. Model ids are hard-coded and unverified against the provider [code: shared/llm/client.py:57-59]. Embeddings bypass the router entirely [code: services/rag/app/core/embedder.py:48-51].

## Goal
Every model request — from a VC-firm or startup agent, workflow step or service — is decided by a versioned policy: **ALLOW** (a specific open-source or API-key model, with fallbacks of equal or stricter class), **DENY** (reason code), or **REQUIRE_APPROVAL** (human checkpoint, F09).

## In scope
1. Model catalog (config): open-source self-hosted models (Ollama today; optional vLLM) and API-key licensed models (Anthropic today; others optional), with license type, hosting, allowed data classes, cost, status.
2. Routing policy (config, versioned): inputs persona, role, tenant plan tier, tenant AI policy, task type, data class, workflow/step, remaining budget.
3. Policy engine + `ModelGateway` inside `shared/llm`, placed between F02 pre-guards and post-guards.
4. Permission integration with Keycloak roles (`admin`, `partner`, `analyst`, `viewer` [code: infrastructure/keycloak/realm-export.json]) and startup roles from F04.
5. API-key handling (server-side secrets; optional per-tenant BYOK).
6. LangChain-compatible chat-model and embeddings adapters so F20 agents use the gateway, never providers directly.
7. Budgets/quotas hook used by F06.

## Out of scope
Choosing which extra providers or open-weights models to adopt (`[DECISION NEEDED]`); Bedrock (F18); fine-tuning; pricing.

## Tenant boundary
Routing decisions use only the request's tenant policy; decision logs are tenant-scoped and content-free.

## Acceptance gate (G5)
Table-driven policy tests (every persona × task × data class row in `design.md` §3) pass; deny-by-default proven; no provider call outside the gateway (shared with F02-NR-01).
