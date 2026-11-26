# Steering — Repository Structure and Conventions

## Where things live (verified 2026-11-14)
| Path | Contents |
|---|---|
| `services/<name>/app/{api,core,models,schemas,consumers}` | Each of the 13 services (FastAPI) |
| `services/<name>/tests/{unit,integration}` | Per-service tests |
| `services/<name>/alembic/` | Migrations (not every service has one — risk, approval and agent-runtime have no `alembic/` dir) [code: directory listing] |
| `shared/{auth,db,events,llm,models,utils}` | Cross-service libraries — the right place for tenancy and guardrail chokepoints |
| `frontend/` | VC-firm Next.js app |
| `infrastructure/` | Docker configs, Keycloak realm |
| `tests/{integration,e2e}` | Cross-service tests (`e2e/` is empty) |
| `docs/` | Analysis, architecture, deployment, testing, competitive docs |
| `specs/` | This spec system |
| `.claude/agents/`, `.claude/skills/vcos-sdd/` | Development-harness agents and workflow skill |

## Conventions
- Feature folders: `specs/features/F<nn>-<kebab-name>/`; IDs never reused.
- New tenant-scoped tables inherit `TenantAwareBase` [code: shared/models/base.py:14] and ship with an RLS migration (rule `R-TEN-03`).
- Cross-cutting guards go in `shared/` (one chokepoint), never copied per service.
- Every new Kafka event subclasses `BaseEvent` so it carries `tenant_id` [code: shared/events/schemas.py:8].
- Docs that state current status must update `docs/GAP_ANALYSIS.md` or reference a newer audit.
