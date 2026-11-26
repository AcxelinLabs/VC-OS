# VC-OS — Architecture Changes for Single-Laptop Local Deployment

**Date:** 2026-07-15
**Companion documents:** [SOLUTION_DESIGN.md](SOLUTION_DESIGN.md), [DEPLOYMENT_PLAN.md](DEPLOYMENT_PLAN.md), [../GAP_ANALYSIS.md](../GAP_ANALYSIS.md), [../SOLUTION_ARCHITECTURE.md](../SOLUTION_ARCHITECTURE.md)

## 1. Context

`docs/AWS_DEPLOYMENT.md` and `docs/SOLUTION_ARCHITECTURE.md` describe cloud/production targets. Neither addresses the immediate, practical need: **run the whole platform on one developer's laptop via Docker**, reliably and without starving the machine. `docker-compose.yml` / `docker-compose.infra.yml` already existed as the intended local-dev path, but auditing them while building this plan surfaced that **the full stack could not actually build or run as committed** — several fixes below are bug fixes, not just optimizations, and were required before "dockerize and run locally" was even possible. All changes are local-dev-scoped; nothing here touches the AWS target architecture in `SOLUTION_ARCHITECTURE.md` (Phase 2).

> **Correction (2026-11-14).** §3.1 and §3.2 below originally said Ollama could be turned off (`llm-local` profile) once `LLM_LOCAL_PROVIDER=anthropic` was set. That was wrong: embeddings bypass the LLM router and call Ollama directly (`services/rag/app/core/embedder.py:48-51`, `services/entity/app/core/canonicalizer.py:59`), so with Ollama off, RAG indexing and entity canonicalization fail. Ollama is now back in the **core** profile in `docker-compose.infra.yml`; `LLM_LOCAL_PROVIDER=anthropic` only removes the need for the llama3.2 chat model, not for Ollama. Embedding models are not pulled automatically — see `DEPLOYMENT_PLAN.md` §4. Tracked as `specs/system/tasks.md` SYS-T05.

## 2. What was actually broken (fixed as part of this change)

| # | Problem | Why it blocked local Docker deployment | Fix |
|---|---|---|---|
| 1 | `frontend/Dockerfile` did not exist | `docker-compose.yml` builds `context: ./frontend, dockerfile: Dockerfile` — `docker compose up --build` would fail outright on the frontend service | Added a 3-stage Next.js `Dockerfile` (deps → build → standalone runner), `output: "standalone"` added to `next.config.mjs` |
| 2 | No `.dockerignore` anywhere | Every backend service's build context is the whole repo root (`context: .`); without exclusions, `.git`, other services' code, and (if present locally) `frontend/node_modules` all get sent to the Docker daemon on every build — slow on a laptop, especially over Docker Desktop's VM boundary | Added root `.dockerignore` and `frontend/.dockerignore` |
| 3 | `x-service-defaults` in `docker-compose.yml` referenced a network key `vc-os-network` that was never declared anywhere in either compose file (only the implicit `default` network was renamed to that string in `docker-compose.infra.yml`) | Compose would reject the whole stack: *"service ... refers to undefined network vc-os-network"* | Removed the explicit `networks:` list; services now attach to the implicit default network, which `docker-compose.infra.yml`'s `networks.default.name: vc-os-network` already renames correctly |
| 4 | `infrastructure/keycloak/realm-export.json` only defines the confidential `vc-os-api` client; `frontend/src/lib/auth.tsx` initializes `keycloak-js` with `clientId: vc-os-frontend`, which doesn't exist in the realm | Every login attempt in a real (non-mocked) run would fail with a Keycloak "client not found" error | Added a public `vc-os-frontend` client (PKCE S256, matching how `keycloak-js` negotiates by default) with the same `tenant_id` protocol mapper as the API client |
| 5 | `docker-compose.yml`'s frontend service set `NEXTAUTH_URL`/`NEXTAUTH_SECRET` and a single `NEXT_PUBLIC_API_BASE` — the frontend uses `keycloak-js` directly (no NextAuth anywhere in the codebase, confirmed in `../GAP_ANALYSIS.md` §B2) and reads `NEXT_PUBLIC_KEYCLOAK_URL`/`_REALM`/`_CLIENT` and `NEXT_PUBLIC_API_URL`, not `_API_BASE` | Dead env vars did nothing; the real ones the frontend reads were never set, so it silently fell back to hardcoded defaults (`localhost:8180`, which nothing listens on — Keycloak is mapped to `8080`) | Removed the dead vars; set the real ones as Next.js **build args** (required — `NEXT_PUBLIC_*` values are inlined at build time, not read from container runtime env) with correct values |
| 6 | `frontend/src/lib/api.ts` calls one `API_BASE` for screening, memo, financial, risk, portfolio, approval, and agent-runtime endpoints — but there are 13 independent services on 13 different ports/hostnames and **no API gateway or reverse proxy exists anywhere in the repo** | The frontend, as committed, could reach at most one backend service correctly; every other feature area would 404 | Used Next.js's built-in `rewrites()` (already partially present, but pointed at a single non-existent unified backend) as a lightweight in-process reverse proxy: each `/api/v1/<prefix>/*` path is routed server-side to the correct service's Compose DNS name. No extra container needed. |

None of these are hypothetical — each was confirmed by reading the actual source (not inferred), consistent with the audit methodology in `../GAP_ANALYSIS.md`.

## 3. Architecture changes for laptop resource fit (optimizations, not bug fixes)

### 3.1 Compose profiles replace "everything always on"

The original `docker-compose.infra.yml` started **15 infrastructure containers unconditionally** on `make dev` — including Temporal, the full Prometheus/Grafana/Loki/OTel stack, Langfuse, and Ollama — on top of 13 app services and the frontend (29 containers total). Two of those are worth calling out specifically:

- **Temporal runs but is never used.** `services/agent-runtime` has its own bespoke async workflow engine (`core/workflow_engine.py`) and contains zero Temporal SDK imports (confirmed in `../GAP_ANALYSIS.md` §A10). The Temporal + Temporal UI containers were pure overhead on every laptop boot with no functional payoff.
- **The observability stack (OTel Collector, Prometheus, Grafana, Loki) and Langfuse** are valuable for debugging but not required for the product to function — screening still scores deals and memo still drafts memos with zero metrics/tracing infrastructure running.

**Change:** these are now gated behind Compose `profiles` (`workflow`, `observability`, `llm-tracing`, `llm-local`) in `docker-compose.infra.yml`. Default `docker compose up` / `make dev` now starts only the **core** profile — the 7 infra containers the 13 services structurally depend on (Postgres, Redis, Kafka+Zookeeper, Qdrant, Neo4j, Keycloak) plus the services and frontend themselves. Full-stack behavior is preserved and one command away (`make dev-full`), it's just no longer the forced default.

### 3.2 LLM routing gets a no-GPU path

`shared/llm/client.py` hard-routes the "extraction/classification/summarize_short" task tier to local Ollama with no alternative. Ollama inference on CPU-only hardware is slow enough to make ingestion/entity/screening feel broken, and running a capable local model (llama3.2 8B+) needs 6-10GB of RAM or VRAM on top of everything else.

**Change:** added `LLM_LOCAL_PROVIDER` env var (`ollama` default, `anthropic` alternative). Setting it to `anthropic` routes that tier to Claude Haiku instead — same task-routing shape, same call sites, zero code changes needed in any of the 13 services (they all go through the shared router). This removes the need for the llama3.2 chat model (the largest part of Ollama's footprint) but **not** for Ollama itself — embeddings still run on Ollama's `nomic-embed-text` (see the correction note at the top). In this mode `OLLAMA_MEM_LIMIT=1024m` is enough. GPU-equipped laptops can keep the default (`ollama`) for cost/latency reasons.

### 3.3 Resource governance

No container in the original compose files had a memory or CPU limit. On a shared laptop (running an IDE, browser, and the stack simultaneously), one runaway container — most plausibly Kafka's or Neo4j's JVM heap defaulting to a fraction of *host* RAM rather than the container's cgroup limit — can starve everything else.

**Change:** every service now has `mem_limit` / `mem_reservation` / `cpus` set, grouped into tiers (tiny/small/medium/large for infra, service/service-heavy/frontend for app containers) — see `SOLUTION_DESIGN.md` §3 for exact numbers and the reasoning per tier. Kafka and Neo4j additionally get explicit JVM heap caps (`KAFKA_HEAP_OPTS`, `NEO4J_server_memory_heap_max__size`) so their JVMs respect the container limit instead of sizing themselves off host RAM and getting OOM-killed under cgroup pressure.

## 4. What did NOT change

- **Service boundaries, business logic, data models** — untouched. This is a deployment/config change only.
- **The AWS target architecture** (`../SOLUTION_ARCHITECTURE.md` Phase 2) — unaffected; this work is entirely Phase-1-adjacent (local dev quality), not a step toward or away from the AWS migration.
- **Kafka/Qdrant/Neo4j/Keycloak as the core stack** — kept as-is per `../SOLUTION_ARCHITECTURE.md` ADR guidance (don't rip out working infra to chase a cloud parity goal prematurely).
- **The startup-tier gaps, tenant isolation gaps, and feature-completeness gaps documented in `../GAP_ANALYSIS.md`** — out of scope here; this document is purely about making the *existing* feature set runnable and laptop-friendly, not closing product gaps.

## 5. Risk notes

- The Next.js-rewrites-as-gateway approach (§2, item 6) is a reasonable **local-dev** solution but is not a substitute for a real API gateway in Phase 2 (AWS API Gateway is already the plan there, per `../AWS_DEPLOYMENT.md` §2). Don't extend this pattern into a production dependency.
- The public Keycloak client added in §2 item 4 uses PKCE with no client secret, which is correct for a public SPA client — do not add a `secret` field to it or set `publicClient: false`, which would break the `keycloak-js` flow the frontend already implements.
- Resource limits are sized for a **32GB+ RAM, 8+ core** laptop running the core profile; see `DEPLOYMENT_PLAN.md` §6 for guidance if your machine is smaller, or if you want the full profile set.
