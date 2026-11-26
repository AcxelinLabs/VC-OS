---
inclusion: always
---

# Tech steering — VC-OS

Canonical content: #[[file:specs/steering/tech.md]]

Essentials:
- Backend: **Python 3.12 + FastAPI**, 13 services under `services/` (each `FROM python:3.12-slim`). Frontend: TypeScript/Next.js in `frontend/`.
- As built: PostgreSQL 16, Qdrant, Neo4j, Redis, Kafka, Keycloak, Ollama + Anthropic API, Docker Compose. Object storage via boto3 S3 client, but no local S3-compatible container yet (F17-T07).
- Not in code yet (specified only): LangChain/LangGraph (F20), model gateway + routing (F19), Langfuse wiring / MLflow / governance (F21), agent memory (F22), AWS target (F18).
- Design only against the "as built" column unless a task builds the target piece.
