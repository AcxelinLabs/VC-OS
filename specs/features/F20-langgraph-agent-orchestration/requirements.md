# F20 Agent Orchestration — Requirements

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G1 not yet approved

## 1. Previous requirements

| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F20-PR-01 | Multi-step agents chaining screening → research → financial → memo → risk | [doc: docs/CUSTOMER_PRESENTATION.md Slide 4 #11] | Implemented on a bespoke engine (4 workflows) | [doc: docs/GAP_ANALYSIS.md §A10] |
| F20-PR-02 | Human checkpoints in workflows | Slide 4 #11 | Not implemented | §D5 |
| F20-PR-03 | Orchestration on Step Functions with wait-for-callback approvals | [doc: docs/AWS_DEPLOYMENT.md §13.6] | Not implemented (target) | §A10 |
| F20-PR-04 | Temporal workflow engine | `docker-compose.infra.yml` (container) | Provisioned, never used by code | §A10 |
| F20-PR-05 | Practice-mode engine on agent-runtime | Slide 12 | Not implemented | Slide 12 itself marks it missing |
| F20-PR-06 | Execution trace per step (duration, tokens) | Slide 4 #11 | Implemented in bespoke engine | §A10 |

## 2. New requirements

| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F20-NR-01 | THE SYSTEM SHALL implement each existing workflow as a LangGraph graph producing the same service calls and outputs as the current engine for the same inputs. | Parity tests on synthetic fixtures (recorded HTTP) |
| F20-NR-02 | WHEN a run starts, THE SYSTEM SHALL set immutable run context {tenant_id, persona, user_sub, roles, plan_tier, workflow_type} from the verified token; nodes SHALL NOT modify it. | State-mutation test |
| F20-NR-03 | THE SYSTEM SHALL obtain every model through the F19 gateway adapters (`GatewayChatModel`, `GatewayEmbeddings`). | CI check: no direct LangChain provider classes (e.g. `ChatAnthropic`, `ChatOllama`) in agent code |
| F20-NR-04 | THE SYSTEM SHALL give each agent only the tools on its allow-list; tools SHALL call sibling services with the initiating user's token. | Scope tests: disallowed tool unavailable; downstream RBAC enforced |
| F20-NR-05 | WHEN a workflow belongs to the startup persona, THE SYSTEM SHALL expose only startup tools and SHALL deny VC-only tools. | Persona tests |
| F20-NR-06 | THE SYSTEM SHALL persist graph checkpoints in Postgres in tenant-scoped, RLS-protected tables, keyed by run (thread) id plus tenant. | Cross-tenant checkpoint read test returns nothing |
| F20-NR-07 | WHEN a node requires human approval (F09 policy, F19 REQUIRE_APPROVAL, or an F02 flag), THE SYSTEM SHALL interrupt the run, publish an approval request, and resume only on an authorised decision. | Interrupt/resume test |
| F20-NR-08 | THE SYSTEM SHALL stop a run that exceeds its max steps, timeout or cost budget, recording the reason. | Limit tests |
| F20-NR-09 | WHEN any node fails a guard or a tool call fails, THE SYSTEM SHALL not continue past that node without a defined retry or human decision. | Failure-path tests |
| F20-NR-10 | THE SYSTEM SHALL emit a span and an evaluation record per node (F21; format in `specs/system/design.md` §3). | Trace test |
| F20-NR-11 | THE SYSTEM SHALL run the new engine behind a per-workflow feature flag until parity and G5 are met. | Flag tests |
| F20-NR-12 | THE SYSTEM SHALL keep the existing agent-runtime public API compatible (`/api/v1/workflows/run`, `/status` used by the frontend [code: frontend/src/lib/api.ts:85-89]). | Frontend contract test |

## 3. Open items
- `[DECISION NEEDED]` LangGraph (this spec) vs. keeping the bespoke engine vs. Temporal; remove the Temporal container once decided.
- `[DECISION NEEDED]` Use of any hosted LangChain products (LangSmith, LangGraph Platform) — affects where tenant data goes.
- `[UNVERIFIED]` Exact step lists and HTTP contracts of the four workflows (F20-T01 extracts them).
