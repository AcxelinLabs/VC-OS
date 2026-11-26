# F22 Agent Memory — Plan

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G3 not yet approved

| Step | Content | Tasks | Exit |
|---|---|---|---|
| 0 | Retention periods; conversation window | human | recorded |
| 1 | Verify agent-runtime models and registries | T01 | evidence |
| 2 | Memory API + namespaces; M3 tables + Qdrant collection | T02, T03 | isolation tests |
| 3 | Writer node with guards + provenance | T04 | poisoning + grounding suites |
| 4 | Retention/deletion; conversation memory | T05, T06 | tests |
| 5 | Traces | T07 | trace test |

**Dependencies:** F01 (RLS), F02 (guards), F20 (graphs, checkpointer), F21 (tracing).
