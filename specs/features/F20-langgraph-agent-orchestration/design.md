# F20 Agent Orchestration — Design

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G2 not yet approved

## 1. Components
| Component | Responsibility |
|---|---|
| `RunContext` (pydantic, frozen) | tenant_id, persona, user_sub, roles, plan_tier, workflow_type, bearer token reference (never stored in state) |
| Graph state | `RunContext` + workflow data (ids and references, not document bodies) + step records |
| Supervisor graph | routes to specialist sub-graphs by workflow type and step |
| Specialist agents | VC: screening, financial, market, risk, memo · Startup: deck-coach, improvement-memo, practice-interviewer |
| Tool layer (LangChain `@tool`) | one tool per sibling-service endpoint; allow-list per agent; forwards caller token; validates responses. Builds on the existing in-memory tool and agent registries [code: services/agent-runtime/app/core/tool_registry.py:66] [code: services/agent-runtime/app/core/agent_registry.py] — contents to be mapped in F20-T01 |
| Guard nodes | wrap F02 pre/post checks around model nodes |
| Checkpointer | LangGraph Postgres checkpointer on tenant-scoped tables with RLS (F01-R-02) |
| Interrupt handler | `interrupt()` at checkpoint nodes → `vc.approval.requested` (event schema exists [code: shared/events/schemas.py:52-59]) → resume via `Command(resume=…)` on approval |
| Limits | recursion/step limit, timeout, budget from F19 |

## 2. Agent → tool allow-lists (proposal)
| Agent | Persona | Tools (service endpoints) |
|---|---|---|
| screening | VC | screening score/scorecard, rag retrieve |
| financial | VC | financial KPIs/anomalies |
| market | VC | market-intel report |
| risk | VC | risk analyze/flags |
| memo | VC | memo generate/get, rag retrieve |
| deck-coach | Startup | ingestion upload status, screening score (own sandbox only) |
| improvement-memo | Startup | memo generate in improvement mode (F05), rag retrieve (own sandbox + platform reference data F16) |
| practice-interviewer | Startup | none except reading own deck summary; conversation only (F15) |

## 3. Flow (example: full_diligence)
```
START → load RunContext → [market] → [financial] → [screening ∥ risk] → guard → [memo draft]
      → checkpoint node: interrupt (partner approval, F09) → on approve → publish memo → END
                                                        → on reject → END (status rejected)
```

## 4. Threat model
| Threat | Mitigation |
|---|---|
| Agent calls a tool outside its role | allow-list binding at graph build time (NR-04) |
| Privilege escalation via service super-token | caller token forwarding; no service-wide token |
| Cross-tenant checkpoint access | RLS on checkpoint tables; tenant in thread key (NR-06) |
| Injection steering tool choice | tools bound statically per agent; model cannot add tools; F02 flags |
| Runaway loops / cost | step, time and budget limits (NR-08) |
| Sensitive data in state/traces | state holds ids/references; F02 redaction; F21 content-free spans |

## 5. Migration
Per workflow: extract contract (T01) → graph implementation → parity tests with recorded HTTP → flag on for synthetic tenant → flag on for real tenants after G5.

## 6. Traceability
NR-01 → T02–T05 · NR-02 → T02 · NR-03 → T02 + CI · NR-04, 05 → T06 · NR-06 → T07 · NR-07 → T08 · NR-08, 09 → T09 · NR-10 → T10 · NR-11, 12 → T11
