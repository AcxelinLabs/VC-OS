# Steering — Technology

Two columns, never mixed: **as built** (verified) and **target** (planned, not in code). Specs must say which one they target.

| Concern | As built (verified) | Target (Phase 2, not started) |
|---|---|---|
| Languages | Backend **Python 3.12** in all 13 services (`FROM python:3.12-slim`, `requires-python >=3.12`) [code: services/*/Dockerfile, services/*/pyproject.toml — checked 2026-11-15]; frontend TypeScript/Next.js [code: frontend/package.json] | unchanged — new backend work (F19–F22) stays Python so LangChain/LangGraph run in-process |
| Services | 13 FastAPI services, one Docker container each [doc: docs/GAP_ANALYSIS.md §A4] | Lambda + Fargate Spot [doc: docs/AWS_DEPLOYMENT.md §3] |
| Object storage | boto3 S3 client in ingestion, supports `AWS_ENDPOINT_URL` for S3-compatible stores [code: services/ingestion/app/core/s3_client.py:16-29]; **no S3-compatible container in compose**, so local uploads need real AWS credentials [code: docker-compose.infra.yml — grep 2026-11-15] | MinIO locally (F17-T07); S3 on AWS |
| Relational DB | PostgreSQL 16, single schema, all services connect as `vcosadmin` (the container superuser) [code: .env.example:33] [code: docker-compose.infra.yml postgres] | Aurora Serverless v2, schema per service, RLS |
| Tenant model | `TenantAwareBase.tenant_id` column, indexed, NOT NULL [code: shared/models/base.py:14-30]; filtering by hand in each query; **no RLS** [doc: docs/GAP_ANALYSIS.md §A11] | Postgres RLS + `SET LOCAL app.current_tenant` |
| DB session | Plain async session, no tenant context [code: shared/db/session.py:26-34] | Tenant-bound session |
| Auth | Keycloak realm `vc-os`, RS256 JWT, **audience not verified**, `org_id` fallback for tenant, JWKS cached for process lifetime [code: shared/auth/middleware.py:16-26, 41-46, 60] | Cognito, two pools |
| Events | Kafka, 7 topics, every event carries `tenant_id` [code: shared/events/schemas.py:8-11] | EventBridge |
| Vector store | Qdrant, `tenant_id` filter on every search/delete [doc: docs/GAP_ANALYSIS.md §A7] | Aurora pgvector |
| Graph | Neo4j, tenant property on nodes [doc: docs/GAP_ANALYSIS.md §A8] | Neptune |
| Cache | Redis, used only by RAG embedder; key `emb:{sha256(text)}` — **not tenant-scoped** [code: services/rag/app/core/embedder.py:16-19, 70-78] | ElastiCache |
| LLM (text) | `shared/llm/client.py` `LLMRouter` — Ollama llama3.2 or Claude Haiku (cheap tier, via `LLM_LOCAL_PROVIDER`), Claude Sonnet, Claude Opus; used across 30 service files [code: shared/llm/client.py] | Bedrock |
| LLM (embeddings) | **Bypasses the router**: direct Ollama `/api/embeddings`, `nomic-embed-text` [code: services/rag/app/core/embedder.py:48-51] [code: services/entity/app/core/canonicalizer.py:59] | Titan embeddings |
| Prompt-injection / PII / PHI guards | **None found** in `services/` or `shared/` (grep 2026-11-14; only a HIPAA mention in a docstring and the word "Guardrails" in eval's API title) [code: services/risk/app/core/compliance_checker.py:18] [code: services/eval/app/main.py:42] | Bedrock Guardrails [claimed: docs/CUSTOMER_PRESENTATION.md Appendix B] |
| Agent orchestration | Bespoke async engine over HTTP, 4 workflows, no pause/resume [doc: docs/GAP_ANALYSIS.md §A10, §D5]; no LangChain/LangGraph in code [code: grep 2026-11-14] | Phase 1: LangGraph (F20); Phase 5: managed hosting per F18 |
| Model selection | Fixed task-type routing; model ids hard-coded except the cheap tier (`ANTHROPIC_CHEAP_MODEL`) [code: shared/llm/client.py:52-59] | Policy-driven gateway by persona, role, plan tier, task, data class; open-source and API-key models (F19) |
| LLM observability | OTel tracer setup in every service [code: shared/utils/tracing.py:12-25]; Langfuse container in `llm-tracing` profile but **no code sends to it** [code: grep 2026-11-14] | Tenant-tagged LLM traces, prompt registry, eval-in-CI (F21) |
| MLOps / governance | None (no model registry, AI inventory or policy-as-code) [code: grep 2026-11-14] | F21 |
| Local deployment | Docker Compose with profiles; Ollama is core [code: docker-compose.infra.yml]; full stack never run end to end [doc: docs/deployment/DEPLOYMENT_PLAN.md] | Terraform |
| Tests | ~470 test functions; no CI config in repo; `tests/e2e/` empty [doc: docs/GAP_ANALYSIS.md §F] [doc: docs/testing/TEST_ARCHITECTURE.md §2.4] | CI gate on every PR |

**Rule:** a design may assume only the "as built" column unless its plan includes the tasks that build the target piece it needs.
