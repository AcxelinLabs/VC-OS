# F20 Agent Orchestration — Plan

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G3 not yet approved

| Step | Content | Tasks | Exit check |
|---|---|---|---|
| 0. Decision | LangGraph vs alternatives; hosted products yes/no; Temporal container fate | human | recorded |
| 1. Contracts | Extract the four workflows' steps and HTTP contracts; record fixtures | F20-T01 | contracts reviewed |
| 2. Skeleton | RunContext, state, gateway adapters, guard nodes | F20-T02 | unit tests |
| 3. Workflows | market_scan → portfolio_health → startup_intake → full_diligence, each at parity | F20-T03–T05 | parity tests |
| 4. Safety | tool allow-lists, persona split, checkpointer + RLS, interrupts, limits | F20-T06–T09 | scope/tenant/limit tests |
| 5. Observability | per-node spans + eval records | F20-T10 | trace test |
| 6. Cut-over | flags, API compatibility, retire bespoke engine | F20-T11, T12 | G5, G6 |

**Dependencies:** F01 (RLS for checkpoints), F02 (guards), F19 (gateway adapters), F21 (tracing). Startup agents wait for F04–F06; practice-interviewer is specified in F15.
**Rollback:** per-workflow flag back to the bespoke engine until it is retired.
