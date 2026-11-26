# VC-OS — Local Docker Deployment Plan

**Date:** 2026-07-15
**Companion documents:** [ARCHITECTURE_CHANGES.md](ARCHITECTURE_CHANGES.md), [SOLUTION_DESIGN.md](SOLUTION_DESIGN.md)

This plan has not been executed end-to-end in the environment used to write it (no running Docker daemon was available there — see `../testing/TEST_RESULTS.md` §1 for the same constraint hit during test execution). Every step below is grounded in the actual compose files, Dockerfiles, and source code as they now stand after the fixes in `ARCHITECTURE_CHANGES.md`. Treat §7 (verification) as the acceptance test for a first real run, and report back anything that deviates so this plan can be corrected.

## 1. Prerequisites

| Requirement | Minimum | Notes |
|---|---|---|
| OS | Windows 11 / macOS / Linux | This plan was authored on Windows; commands given for both PowerShell and POSIX shell where they differ |
| Docker | Docker Desktop 4.3+ (or Docker Engine + Compose plugin on Linux) with **Compose V2** | `docker compose version` should report v2.x. Profiles (used throughout) require Compose V2, not the legacy `docker-compose` v1 binary |
| RAM | 32GB+ for the core profile with headroom; 16GB is workable but tight (see §6) | Per budget in `SOLUTION_DESIGN.md` §3 |
| CPU | 8+ cores recommended | `cpus` limits are soft ceilings; more cores means less time-slicing contention |
| Disk | 20GB+ free | Docker images + 6 named volumes (Postgres/Kafka/Qdrant/Neo4j data grows with usage) |
| GPU | Optional | Only relevant if using `llm-local` profile with `LLM_LOCAL_PROVIDER=ollama` — see §3 |
| Anthropic API key | Required | Every LLM call in the system ultimately needs one — there is no fully-offline mode |

Windows-specific: use the **WSL2 backend** for Docker Desktop (Settings → General → "Use the WSL 2 based engine"), not Hyper-V — meaningfully better I/O performance for Postgres/Kafka/Neo4j's volume-heavy workloads.

## 2. First-time setup

```bash
# 1. Clone and enter the repo (skip if already checked out)
cd VC-OS

# 2. Python dev tooling (used for tests/lint, not for running services — those run in Docker)
make setup-dev
# This copies .env.example -> .env — you still need to edit it (next step).

# 3. Edit .env
#    Required: ANTHROPIC_API_KEY=sk-ant-...
#    Everything else has working defaults for local Docker use.
```

On Windows without `make` installed, run the equivalent manually:
```powershell
pip install uv
uv pip install -r requirements-dev.txt
Copy-Item .env.example .env
# then edit .env in your editor
```

## 3. Decide your LLM mode (before first build)

| Situation | `.env` setting | Compose profile |
|---|---|---|
| Situation | `.env` settings | Ollama models to pull |
|---|---|---|
| No GPU | `LLM_LOCAL_PROVIDER=anthropic`, `OLLAMA_MEM_LIMIT=1024m` | `nomic-embed-text` only |
| NVIDIA GPU with 8GB+ VRAM, `nvidia-container-toolkit` installed | `LLM_LOCAL_PROVIDER=ollama` (default); uncomment the GPU block in the `ollama` service | `nomic-embed-text` and `llama3.2` |
| GPU present but you'd rather keep it simple | `LLM_LOCAL_PROVIDER=anthropic`, `OLLAMA_MEM_LIMIT=1024m` | `nomic-embed-text` only |

**Ollama always runs** (core profile): embeddings for RAG and entity canonicalization call it directly and are not affected by `LLM_LOCAL_PROVIDER`. *(Corrected 2026-11-14 — an earlier version said Ollama could be skipped.)* Running llama3.2 on CPU works but makes extraction/classification calls noticeably slower than the cloud path.

## 4. Build and run — core profile (recommended default)

```bash
make dev
# equivalent to: docker compose up --build
```

This builds and starts, in dependency order: Postgres → Redis → Kafka/Zookeeper → Qdrant → Neo4j → Keycloak (core infra, unprofiled) → all 13 app services → frontend. First build will take several minutes (Python/Node dependency installation inside each image); subsequent builds are fast due to Docker layer caching, and are now meaningfully faster than before this change thanks to the added `.dockerignore` files (see `ARCHITECTURE_CHANGES.md` §2 item 2).

**First run only — pull the Ollama models** (they are not pulled automatically; until they are, RAG indexing and entity canonicalization fail with a model-not-found error):

```bash
docker compose exec ollama ollama pull nomic-embed-text
docker compose exec ollama ollama pull llama3.2   # only if LLM_LOCAL_PROVIDER=ollama
```

Models persist in the `ollama_data` volume, so this is a one-time step unless you run `make clean`.

Watch the terminal for the Keycloak realm import log line (`Realm 'vc-os' imported`) and each service's Uvicorn "Application startup complete" — these are the practical signal that the stack is actually up, ahead of running the formal health checks in §7.

## 5. Build and run — full profile (optional)

```bash
make dev-full
# equivalent to: COMPOSE_PROFILES=workflow,observability,llm-tracing,llm-local docker compose up --build
```

Only do this if your laptop meets the "full profile" budget in `SOLUTION_DESIGN.md` §3.2 (≈29GB). You can also enable individual profiles instead of all four:

```bash
COMPOSE_PROFILES=observability docker compose up --build
```

## 6. Reduced-footprint variant (16GB laptops)

The core profile (§4) budgets ≈17.5GB, which is workable but leaves little headroom on a 16GB machine once the OS, Docker Desktop's VM, an IDE, and a browser are also running. If you're on 16GB:

1. Stop non-essential core-profile containers you're not actively using for the feature you're testing — e.g. if you're only working on `screening`/`memo`, you don't need `neo4j` (entity graph) or `qdrant` (RAG) running: `docker compose stop neo4j qdrant entity rag`. Services that depend on them will fail health checks but won't crash the rest of the stack.
2. Set `LLM_LOCAL_PROVIDER=anthropic` and `OLLAMA_MEM_LIMIT=1024m` — Ollama then only serves the small embedding model, saving ~2GB versus running llama3.2.
3. Reduce Docker Desktop's own memory allocation ceiling (Settings → Resources) only after confirming the above two steps are enough headroom — don't reduce it below the sum of your active containers' `mem_limit`s or you'll see OOM kills instead of graceful degradation.
4. As a last resort, run a subset of services natively (outside Docker) per-service using each service's own `pyproject.toml` (`pip install -e .` inside `services/<name>/`) against the still-Dockerized core infra — trades convenience for a smaller container footprint.

## 7. Verification (smoke test)

Run these after `make dev` reports all containers started, in order:

```bash
# 1. Core infra health
curl -sf http://localhost:8080/health/ready   # Keycloak
curl -sf http://localhost:6333/healthz        # Qdrant
# Postgres/Redis/Kafka/Neo4j have Docker healthchecks — `docker compose ps` should show all as "healthy"
docker compose ps

# 2. Each app service's /health endpoint (per x-healthcheck in docker-compose.yml)
for p in 8001 8002 8003 8004 8005 8006 8007 8008 8009 8010 8011 8012 8013; do
  curl -sf http://localhost:$p/health && echo " -> $p OK" || echo " -> $p FAILED"
done

# 3. Frontend
curl -sf http://localhost:3000 > /dev/null && echo "frontend OK"
```

On Windows PowerShell, replace the `for` loop with:
```powershell
8001..8013 | ForEach-Object { try { Invoke-WebRequest -UseBasicParsing "http://localhost:$_/health" -TimeoutSec 3 | Out-Null; "$_ OK" } catch { "$_ FAILED" } }
```

Then a real end-to-end check:

1. Open `http://localhost:3000` in a browser.
2. You should be redirected to Keycloak's login page (realm `vc-os`) — log in as `analyst@vcfund.com` / `analyst123` (seeded in `infrastructure/keycloak/realm-export.json`). If you see a "client not found" error here, the Keycloak client fix in `ARCHITECTURE_CHANGES.md` §2 item 4 didn't take — confirm the realm re-imported (delete the `postgres_data` volume and restart, or use the Keycloak admin console to re-check the `vc-os-frontend` client exists).
3. After login, the dashboard should load. Navigate to the pipeline/startups view — this exercises the `screening` service through the frontend rewrite proxy (`ARCHITECTURE_CHANGES.md` §2 item 6). A blank page or a network error here most likely means a rewrite target is unreachable — check `docker compose logs frontend` and confirm `screening` is healthy.
4. If comfortable, run one real ingestion: upload a sample PDF via the ingestion API (`POST http://localhost:8003/v1/upload/presign` per the existing endpoint) and confirm a job record appears — this exercises Postgres, Kafka, and (if `ingestion` reaches the parsing stage) the LLM router end to end.

## 8. Common failure modes & fixes

| Symptom | Likely cause | Fix |
|---|---|---|
| `docker compose up` fails immediately with a network error | You're on an older Compose that doesn't fully support `include:` or profiles | Upgrade to a current Docker Desktop / Compose V2 release |
| Frontend container fails to build | Missing `NEXT_PUBLIC_*` build args | Confirm you're building via `docker compose build frontend` (which reads the `args:` block in `docker-compose.yml`), not `docker build ./frontend` directly without args |
| Keycloak container unhealthy for a long time then eventually OK | Realm import + first-boot JVM warmup is genuinely slow (30-60s is normal) | Wait for the healthcheck; if it never turns healthy after 2+ minutes, check `docker compose logs keycloak` for a Postgres connection error (Postgres must be healthy first — `depends_on: postgres: condition: service_healthy` should already enforce this) |
| Kafka-dependent services (`ingestion`, `entity`, `rag`, `agent-runtime`) crash-loop at startup | Kafka not yet healthy when they first connect | These have `depends_on: kafka: condition: service_healthy` — if it still happens, check `docker compose logs kafka` for JVM heap issues; the `KAFKA_HEAP_OPTS` cap added in this change should prevent OOM but confirm `kafka`'s container wasn't OOM-killed via `docker compose ps` |
| Neo4j very slow or OOM-killed | Default JVM sizing before this change scaled off host RAM, not the container limit | Already fixed via `NEO4J_server_memory_heap_max__size`/`_pagecache_size` env vars in `docker-compose.infra.yml` — if still an issue, your laptop may need the reduced-footprint variant in §6 |
| Ollama extremely slow | Running llama3.2 on CPU only | Either accept the latency (fine for occasional local testing), switch to `LLM_LOCAL_PROVIDER=anthropic`, or enable the commented GPU passthrough block if you have an NVIDIA GPU |
| Port already in use (e.g. `5432`, `8080`) | Another local Postgres/Keycloak instance already running on the host | Stop the conflicting local process, or remap the host-side port in the relevant compose file (leave the internal port untouched, since other containers depend on the internal DNS name:port) |

## 9. Running tests against the live stack

Once core infra + services are up, per-service integration tests (which use `testcontainers` for their *own* ephemeral Postgres/Kafka rather than the long-running stack) still work independently — see `../testing/TEST_PLAN.md` and `../testing/TEST_RESULTS.md` for what's been verified and what hasn't. The stack from this plan is for interactive/manual verification and future E2E tests (`tests/e2e/`, currently empty per `../GAP_ANALYSIS.md` §F), not a replacement for the automated suites.

## 10. Teardown

```bash
# Stop containers, keep data volumes (fast restart later):
docker compose down

# Stop containers and DELETE all data volumes (clean slate):
make clean
```

Use `make clean` deliberately — it removes Postgres/Kafka/Qdrant/Neo4j data, not just containers.

## 11. Day-2 operations quick reference

| Task | Command |
|---|---|
| Rebuild one service after a code change | `docker compose up --build <service-name>` |
| Tail logs for one service | `docker compose logs -f <service-name>` |
| Shell into a running service container | `docker compose exec <service-name> /bin/bash` |
| Run a DB migration for one service | `docker compose exec <service-name> alembic upgrade head`, or `make migrate` for all |
| Check current resource usage per container | `docker stats` |
| Switch LLM mode without rebuilding | Edit `.env`'s `LLM_LOCAL_PROVIDER`, then `docker compose up -d` (env-only changes don't need `--build`) |
