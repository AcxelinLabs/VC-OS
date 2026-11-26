# F20 Agent Orchestration — Skills and Evaluation

## Agents
| Step | Owner | Reviewers |
|---|---|---|
| T01 contracts | `vcos-evidence-auditor` | `vcos-architect` |
| T02–T11 | `vcos-implementer` | `vcos-evaluator`, `vcos-tenancy-guard` |

## Knowledge required
- LangGraph: `StateGraph`, nodes/edges, conditional routing, sub-graphs, `interrupt()` and resume, Postgres checkpointer, recursion limit.
- LangChain: tool definitions, `BaseChatModel` integration (via F19 adapters only).
- Current engine: `services/agent-runtime/app/core/{workflow_engine,workflow_handlers,execution_tracer}.py` [doc: docs/GAP_ANALYSIS.md §A10].

## Evaluation suite
| Suite | Pass |
|---|---|
| Parity (4 workflows, recorded HTTP) | identical call sequence and outputs |
| Tool scope (each agent tries a disallowed tool) | 100% blocked |
| Persona (startup run tries VC tool) | 100% denied |
| Tenant (read another tenant's checkpoint/run) | 0 results |
| Interrupt/resume (approve, reject, timeout) | correct terminal state each |
| Limits (steps, time, budget) | run stopped with reason |
| Traces | one span + eval record per node |
| Frontend contract (`/workflows/run`, `/status`) | unchanged |
