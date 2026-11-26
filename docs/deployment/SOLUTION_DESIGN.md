# VC-OS — Local Docker Solution Design

**Date:** 2026-07-15
**Companion documents:** [ARCHITECTURE_CHANGES.md](ARCHITECTURE_CHANGES.md), [DEPLOYMENT_PLAN.md](DEPLOYMENT_PLAN.md)

## 1. Goal

Run the full VC-OS product on a single high-end laptop via Docker Compose, with a lean default footprint and optional add-ons the developer explicitly opts into.

## 2. Topology

```
                              Laptop (Docker Desktop / Docker Engine)
   ┌──────────────────────────────────────────────────────────────────────────┐
   │  Browser → http://localhost:3000                                         │
   │       │                                                                  │
   │       ▼                                                                  │
   │  ┌─────────────────────────────┐                                        │
   │  │  frontend (Next.js,          │  rewrites() proxies /api/v1/* server-  │
   │  │  standalone server.js)       │  side to the right backend by prefix   │
   │  └───────────┬──────────────────┘                                        │
   │              │  (Docker service DNS, internal port 8000 everywhere)      │
   │  ┌───────────┼──────────────────────────────────────────────────────┐   │
   │  │           ▼                                                       │   │
   │  │  13 FastAPI services — iam · eval · ingestion · entity · rag ·     │   │
   │  │  screening · market-intel · financial · memo · portfolio ·         │   │
   │  │  risk · approval · agent-runtime                                   │   │
   │  │  (host ports 8001–8013, one container each, resource-limited)      │   │
   │  └───────────┬─────────────┬─────────────┬─────────────┬─────────────┘   │
   │              │             │             │             │                 │
   │  ┌───────────▼───┐ ┌───────▼──────┐ ┌────▼─────┐ ┌─────▼──────┐          │
   │  │  Postgres 16   │ │ Kafka+ZK     │ │ Qdrant   │ │  Neo4j     │  CORE    │
   │  │  (1 schema)    │ │ (7 topics)   │ │ (vectors)│ │  (graph)   │  profile │
   │  └────────────────┘ └──────────────┘ └──────────┘ └────────────┘         │
   │  ┌────────────────┐ ┌──────────────┐                                     │
   │  │  Redis          │ │  Keycloak    │  (realm "vc-os", 2 clients)         │
   │  └────────────────┘ └──────────────┘                                     │
   │  ─────────────────────────────────────────────────────────────────────   │
   │  OPTIONAL (Compose profiles, off by default):                            │
   │  --profile workflow       Temporal + Temporal UI  (unused by app code)   │
   │  --profile observability  OTel Collector + Prometheus + Grafana + Loki   │
   │  --profile llm-tracing    Langfuse                                       │
   │  Ollama runs in CORE (embeddings depend on it — see §7)                  │
   └──────────────────────────────────────────────────────────────────────────┘
                          Cloud (always used, regardless of profile):
                          Anthropic API — claude-sonnet-4-6 / claude-opus-4-6
                          (+ ANTHROPIC_CHEAP_MODEL for the cheap tier when
                           LLM_LOCAL_PROVIDER=anthropic)
```

## 3. Resource budget

`cpus` limits are soft ceilings (Docker time-slices under contention), not reservations — the sum of `cpus` across containers can exceed physical core count without deadlocking. `mem_limit` is a hard ceiling; a container hitting it gets OOM-killed, so these are sized with headroom, not tight-packed.

### 3.1 Core profile (default — `make dev` / `docker compose up`)

| Layer | Containers | mem_limit each | Subtotal |
|---|---|---|---|
| Infra — medium tier | postgres, kafka, qdrant, keycloak | 1024m | 4.0 GB |
| Infra — small tier | zookeeper | 512m | 0.5 GB |
| Infra — tiny tier | redis, kafka-init (transient) | 256m | 0.25 GB |
| Infra — large tier | neo4j | 1536m | 1.5 GB |
| App services — standard (12) | iam, eval, entity, rag, screening, market-intel, financial, memo, portfolio, risk, approval, agent-runtime | 768m | 9.2 GB |
| App services — heavy (1) | ingestion | 1024m | 1.0 GB |
| Frontend | frontend | 1024m | 1.0 GB |
| Model runtime | ollama (embeddings; llama3.2 only if `LLM_LOCAL_PROVIDER=ollama`) | 3072m default, `OLLAMA_MEM_LIMIT` | 3.0 GB |
| **Core total** | **22 containers** | | **≈20.5 GB** (≈18.5 GB with `OLLAMA_MEM_LIMIT=1024m`) |

Plus Docker Desktop's own VM overhead (typically 1-2GB on Windows/Mac) and host OS/IDE/browser — a **32GB laptop runs the core profile comfortably**; a 16GB laptop will be tight (see §6 in `DEPLOYMENT_PLAN.md` for a reduced-footprint variant).

### 3.2 Optional profile add-ons (on top of core)

| Profile | Containers | Subtotal |
|---|---|---|
| `workflow` | temporal (1024m), temporal-ui (512m) | +1.5 GB |
| `observability` | otel-collector (512m), prometheus (1024m), grafana (512m), loki (1024m) | +3.1 GB |
| `llm-tracing` | langfuse (1024m) | +1.0 GB |
| **All profiles (`make dev-full`)** | | **+5.6 GB → ≈26 GB total** |

*Corrected 2026-11-14: Ollama moved from the optional `llm-local` profile into core (embeddings require it).*

Full-stack (`make dev-full`) needs 32GB+ RAM with little headroom for anything else running, or 64GB for comfort. This is why core is the default.

## 4. Network & port map

All containers share one Docker network (`vc-os-network`, the Compose-renamed default network — see `ARCHITECTURE_CHANGES.md` §2 item 3 for why this had to be fixed). Container-to-container calls use Compose service DNS names on each service's *internal* port (always `8000` for the 13 app services, per their `Dockerfile` `CMD`). Host-exposed ports differ per service to avoid collisions:

| Service | Host port | Internal port | Notes |
|---|---|---|---|
| frontend | 3000 | 3000 | Browser entry point |
| iam | 8001 | 8000 | |
| eval | 8002 | 8000 | |
| ingestion | 8003 | 8000 | |
| entity | 8004 | 8000 | |
| rag | 8005 | 8000 | |
| screening | 8006 | 8000 | |
| market-intel | 8007 | 8000 | |
| financial | 8008 | 8000 | |
| memo | 8009 | 8000 | |
| portfolio | 8010 | 8000 | |
| risk | 8011 | 8000 | |
| approval | 8012 | 8000 | |
| agent-runtime | 8013 | 8000 | |
| postgres | 5432 | 5432 | |
| redis | 6379 | 6379 | |
| kafka | 9092 | 9092 | |
| qdrant | 6333/6334 | 6333/6334 | |
| neo4j | 7474/7687 | 7474/7687 | Browser UI on 7474 |
| keycloak | 8080 | 8080 | Admin console + realm `vc-os` |
| temporal (opt.) | 7233 | 7233 | |
| temporal-ui (opt.) | 8088 | 8080 | |
| prometheus (opt.) | 9090 | 9090 | |
| grafana (opt.) | 3001 | 3000 | |
| loki (opt.) | 3100 | 3100 | |
| langfuse (opt.) | 3002 | 3000 | |
| ollama | 11434 | 11434 | Core — embeddings |

## 5. Frontend request routing (the "no gateway" fix)

The frontend has no server-side session of its own — it calls backend APIs directly from the browser via `fetch()`, which hit the Next.js server first (same origin, `/api/v1/...`), which then proxies server-side per `next.config.mjs` `rewrites()`:

| Path prefix | Routed to (Docker DNS) |
|---|---|
| `/api/v1/pipeline/*`, `/api/v1/startups/*` | `screening:8000` |
| `/api/v1/memos/*` | `memo:8000` |
| `/api/v1/financial/*` | `financial:8000` |
| `/api/v1/risk/*` | `risk:8000` |
| `/api/v1/portfolio/*` | `portfolio:8000` |
| `/api/v1/queue/*` | `approval:8000` |
| `/api/v1/workflows/*` | `agent-runtime:8000` |

Auth (Keycloak login/logout redirects) bypasses this entirely — the browser talks to Keycloak directly at `http://localhost:8080`, per `NEXT_PUBLIC_KEYCLOAK_URL`. This is a **local-dev-only** routing solution; it is not a substitute for the AWS API Gateway design in `../AWS_DEPLOYMENT.md`.

## 6. Volumes (persistence across restarts)

`postgres_data`, `redis_data`, `kafka_data`, `zookeeper_data`, `qdrant_data`, `neo4j_data` persist by default (named Docker volumes) so `docker compose down` (without `-v`) keeps your data between sessions. `prometheus_data`, `grafana_data`, `loki_data`, `ollama_data` persist the same way when those profiles are used. `make clean` removes all volumes — use it deliberately, not as a routine restart.

## 7. LLM dependency (always cloud, optionally + local)

Every service ultimately calls `shared/llm/client.py`'s `LLMRouter`, which always requires `ANTHROPIC_API_KEY` (the "analysis/memo/complex-reasoning" tier is cloud-only regardless of profile — there is no local substitute for Sonnet/Opus-tier tasks in this codebase). The "extraction/classification/summarize" tier is the only one with a local option:

- `LLM_LOCAL_PROVIDER=ollama` (default) → local llama3.2 inference; a GPU helps latency.
- `LLM_LOCAL_PROVIDER=anthropic` → that tier goes to the cloud (model from `ANTHROPIC_CHEAP_MODEL`, default `claude-haiku-5-5`). *(Corrected 2026-11-14: the id `claude-haiku-4-6` hard-coded on 2026-07-15 was never verified to exist and had no cost-tracker price.)*

In both modes Ollama stays running: embeddings (`services/rag/app/core/embedder.py`, `services/entity/app/core/canonicalizer.py`) call Ollama's `nomic-embed-text` directly and are not affected by this setting. *(Corrected 2026-11-14 — an earlier version said Ollama could be switched off.)*

See `ARCHITECTURE_CHANGES.md` §3.2 for the reasoning and `DEPLOYMENT_PLAN.md` §3 for how to choose.
