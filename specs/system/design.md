# System Design — VC-OS Multi-Tenant, Multi-Agent Platform

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G2 not yet approved · Targets the **as-built** stack (`steering/tech.md`) unless marked *target*.

![VC-OS architecture and feature status](../../docs/images/vc-os-architecture.svg)

## 1. Trust boundaries

| # | Boundary | Crosses it | Control today | Control required |
|---|---|---|---|---|
| B1 | Browser → frontend/services | user requests | Keycloak JWT [code: shared/auth/middleware.py:55-76] | + audience check, JWKS rotation (F01-NR-04/05) |
| B2 | Service → Postgres | SQL | hand-written `tenant_id` filters; superuser login [code: .env.example:33] | non-superuser role + RLS + tenant-bound session (F01) |
| B3 | Service → Qdrant / Neo4j / Redis | queries, cache | Qdrant + Neo4j tenant filters; Redis key not scoped [code: services/rag/app/core/embedder.py:16-19] | tenant-prefixed keys, isolation tests (F01) |
| B4 | Kafka producer → consumer | events | `tenant_id` in every event [code: shared/events/schemas.py:10] | consumers bind session tenant from event, reject missing (F01-NR-06) |
| B5 | Service → LLM provider | prompts, documents | none | guard pipeline (F02) |
| B6 | Ingested content → AI | decks, models, web pages | none | untrusted-data handling, injection detection (F02) |
| B7 | Agent-runtime → sibling services | workflow calls | HTTP calls [doc: docs/GAP_ANALYSIS.md §A10] | caller token + tenant propagation, endpoint allow-list (F02-NR-10) |
| B8 | Logs / traces (Langfuse, Loki) | text | `[UNVERIFIED]` what is logged | no C3/C4 content, tenant tags (F02-NR-08) |

## 2. Tenancy enforcement — defense in depth

```
JWT (tenant_id, aud) ─► CurrentUser ─► get_db_for(user): set_config('app.current_tenant', :tid, true)
                                            │
                     Postgres RLS: USING (tenant_id = current_setting('app.current_tenant', true))
                                            │
          Qdrant filter · Neo4j tenant property · Redis "t:{tenant}:…" key · S3 tenants/{tenant}/ prefix
                                            │
          LLM context builder: drop any chunk whose tenant_id ≠ request tenant (F02)
                                            │
          Output guard: canary/identifier scan for other tenants before returning
```
Any single layer failing must not expose data; tests exercise each layer with the others disabled (F01 design §4).

## 3. VC-OS runtime as a multi-agent system (product side)

Agent-runtime workflows [doc: docs/GAP_ANALYSIS.md §A10] are treated as agents whose every step runs inside a guarded envelope:

```
Workflow step N
 ├─ 1. Context: tenant_id, user, workflow_id, step purpose, allowed endpoints (allow-list per workflow type)
 ├─ 2. Pre-guard: input classification (C1–C4), PII redaction, injection scan, tenant check of every input item
 ├─ 3. Action: call sibling service with the caller's token, or LLM via GuardedLLMRouter
 ├─ 4. Post-guard: schema/bounds validation, grounding/citation check, leakage scan
 ├─ 5. Evaluate: step record {step, inputs refs, guard decisions, latency, tokens, cost, pass/fail}
 ├─ 6. Checkpoint: IF policy requires human review (F09) or a guard flagged the step → pause, enqueue approval
 └─ 7. Continue or stop; never continue after a failed guard without human approval
```
Existing pieces this builds on: execution tracer [doc: docs/GAP_ANALYSIS.md §A10], approval queue [§D3], eval service cost tracker [§D9]. Missing pieces are delivered by F01, F02, F09.

## 4. Development harness as a multi-agent system (engineering side)

| Agent (`.claude/agents/`) | Owns | Evaluated by |
|---|---|---|
| `vcos-scope-steward` | scope.md, requirements.md (G0, G1) | evidence-auditor, tenancy-guard |
| `vcos-architect` | design.md (G2) | tenancy-guard, evidence-auditor |
| `vcos-planner` | plan.md, tasks.md (G3) | evaluator |
| `vcos-implementer` | code for one task at a time (G4) | evaluator, tenancy-guard |
| `vcos-evaluator` | runs tests and gate checklists, records results (G4, G5) | human approver |
| `vcos-tenancy-guard` | tenancy, PII/PHI, prompt-injection review of every spec and diff | human approver |
| `vcos-evidence-auditor` | no-hallucination check of every doc and report (G1, G2, G6) | human approver |

Flow per feature: steward → (auditor + guard) → architect → (guard + auditor) → planner → (evaluator) → **for each task:** implementer → evaluator → guard → next task → evaluator (G5) → auditor (G6) → human merge. Agents run with least privilege: reviewers are read-only (`Read, Grep, Glob`); only the implementer can edit; only the evaluator and implementer run commands.

## 4a. AI platform layer (target — F19, F20, F21; nothing below exists in code yet)

```
 Agent graph (LangGraph, F20) ── node needs a model ──► GatewayChatModel (LangChain interface, F19)
                                                          │
           F02 pre-guards (classify C1–C4, tenant check, PII, injection)
                                                          │
           F19 policy decision: persona × role × plan × tenant AI policy × task × data class
                 ├─ DENY (reason code) ─► 403 / step fails closed, logged
                 ├─ REQUIRE_APPROVAL ─► F09 checkpoint
                 └─ ALLOW ─► model chain (primary + fallbacks of equal or stricter class)
                                                          │
           provider adapter: Ollama (open-source, self-hosted) · Anthropic API (key) · optional OpenAI-compatible endpoint (vLLM / LiteLLM)
                                                          │
           F02 post-guards ─► result
   every box emits a content-free OTel span + decision record ─► F21 (traces, cost, eval, inventory, governance)
```

## 4b. Data stores — do features need new databases?

Answer (2026-11-15): **no new database engine is required for F01–F26.** One missing *kind* of store must be added for local deployment — S3-compatible object storage — and some features need new logical databases/schemas inside the existing Postgres.

| Store | Status | Used by (existing) | New uses (features) |
|---|---|---|---|
| PostgreSQL 16 | in compose | all services' relational data | RLS (F01); LangGraph checkpoints + long-term agent memory (F20, F22); outcomes (F03); quota (F06); reference schema (F16); separate logical DBs recommended for Langfuse and MLflow backends (F21) — today Langfuse points at the app DB `vcos` [code: docker-compose.infra.yml langfuse DATABASE_URL] |
| Qdrant | in compose | RAG vectors | semantic agent memory collection (F22); reference collection (F16) |
| Neo4j | in compose | entity graph | entity memory for agents (F22); reference graph namespace (F16); firm-profile matching (F14) |
| Redis | in compose | embedding cache | short-lived agent scratch/caches, tenant-prefixed (F22) |
| Kafka | in compose | events | new topics (`vc.approval.decided`, scan jobs) |
| **S3-compatible object storage** | **missing locally** | ingestion presigned uploads | decks, exports (F07, F24), OCR images (F11), MLflow artifacts (F21) → add MinIO (F17-T07) |

Not needed now: a separate time-series DB (portfolio metrics fit Postgres), a document DB, or ClickHouse (only if a future Langfuse major version requires it `[UNVERIFIED]`).

## 5. Traceability

| Requirement | Design element | Feature / task |
|---|---|---|
| SYS-NR-01, 02 | §2 RLS + tenant-bound session, fail closed | F01 |
| SYS-NR-03 | §2 store-level scoping | F01 |
| SYS-NR-04–08 | §3 guard pipeline | F02 |
| SYS-NR-09 | audit log for auth + guard decisions | F01, F02 |
| SYS-NR-10 | CI | SYS-T01 |
| SYS-NR-11 | evidence-auditor + G6 | §4, `rules.md` R-DOC |
| SYS-NR-12 | per-tenant outcome learning | F03 |
| SYS-NR-13, 14 | §4a policy decision + provider adapters | F19 |
| SYS-NR-15 | §4a agent graph | F20 |
| SYS-NR-16, 17 | §4a observability, inventory, change control | F21 |
