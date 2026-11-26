# F17 Local Docker Verification — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F17-PR-01 | Run the full product on one laptop via Docker | user request 2026-07-15 | Built, not run | [doc: docs/deployment/DEPLOYMENT_PLAN.md] |
| F17-PR-02 | Lean core profile, optional add-ons | [doc: docs/deployment/ARCHITECTURE_CHANGES.md §3.1] | Implemented in compose | [code: docker-compose.infra.yml] |
| F17-PR-03 | Ollama required for embeddings | correction 2026-11-14 | Implemented (core) | [code: docker-compose.infra.yml] |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F17-NR-01 | WHEN `make dev` runs on a clean machine meeting the prerequisites, every core container SHALL report healthy. | `docker compose ps` output recorded |
| F17-NR-02 | WHEN the Ollama models are pulled, RAG indexing and entity canonicalization SHALL embed a synthetic PDF successfully. | SYS-T05 output |
| F17-NR-03 | THE SYSTEM SHALL pass every step of the smoke checklist, including Keycloak login with a seeded user and the pipeline page through the frontend rewrites. | Checklist results recorded |
| F17-NR-04 | Measured memory/CPU use SHALL be recorded and the budget table updated with real numbers. | `docker stats` snapshot + doc update |
| F17-NR-05 | Every deviation found SHALL be fixed or documented with a dated note. | Docs diff |
| F17-NR-06 | Development credentials (`changeme_dev`, seeded users) SHALL be documented as local-only and SHALL NOT appear in any non-local configuration. | Config scan |
