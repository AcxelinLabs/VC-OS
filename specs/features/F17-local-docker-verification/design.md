# F17 Local Docker Verification — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

Verification only — no new architecture. Inputs: `docker-compose.yml`, `docker-compose.infra.yml`, `Makefile`, `.env.example`, `docs/deployment/*`.

| Check | Command / method | Evidence recorded |
|---|---|---|
| Build | `make dev` | build log summary |
| Health | `docker compose ps`; health URLs per DEPLOYMENT_PLAN §7 | status table |
| Models | `docker compose exec ollama ollama pull nomic-embed-text` | pull output |
| Embedding path | ingest synthetic PDF → Qdrant point count | count before/after |
| Login + UI | browser login as seeded analyst; open pipeline page | screenshot / page text |
| Resources | `docker stats --no-stream` | table vs. SOLUTION_DESIGN §3 |

Results go to `docs/testing/TEST_RESULTS.md` (new section) with date and machine description (CPU, RAM, OS — no personal identifiers).
