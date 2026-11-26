# F20 Agent Orchestration — Tasks

**Status:** Draft v0.1 (2026-11-14) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F20-T01 | Extract steps + HTTP contracts of the 4 workflows; record HTTP fixtures | NR-01 | contract doc with code evidence | evidence-auditor | — |
| F20-T02 | RunContext, state schema, gateway adapters wiring, guard nodes; CI check for direct provider classes | NR-02, NR-03 | unit tests; CI check | implementer | F19-T08, F02-T03 |
| F20-T03 | `market_scan` + `portfolio_health` graphs | NR-01 | parity tests | implementer | T01, T02 |
| F20-T04 | `startup_intake` graph | NR-01 | parity tests | implementer | T03 |
| F20-T05 | `full_diligence` graph (supervisor + specialists) | NR-01 | parity tests | implementer | T04 |
| F20-T06 | Tool layer with allow-lists, token forwarding, persona split | NR-04, NR-05 | scope + persona tests | implementer | T02 |
| F20-T07 | Postgres checkpointer on RLS tables | NR-06 | cross-tenant checkpoint test | implementer | F01-T05 |
| F20-T08 | Interrupt/resume via approval events | NR-07 | interrupt tests | implementer | T07, F09-T02 |
| F20-T09 | Step/time/budget limits; failure paths | NR-08, NR-09 | limit + failure tests | implementer | T02 |
| F20-T10 | Per-node spans + eval records | NR-10 | trace test | implementer | F21-T03 |
| F20-T11 | Feature flags + API compatibility tests | NR-11, NR-12 | flag + contract tests | implementer | T03–T10 |
| F20-T12 | Retire bespoke engine; decide/remove Temporal container; update docs | — | G6 record | evidence-auditor | T11 + G5 |
