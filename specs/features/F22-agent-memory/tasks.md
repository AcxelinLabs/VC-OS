# F22 Agent Memory — Tasks

**Status:** Draft v0.1 (2026-11-15) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F22-T01 | Map agent-runtime models, tool/agent registries, execution traces | PR-01, PR-02 | evidence note | evidence-auditor | — |
| F22-T02 | `shared/memory` API + namespace schema | NR-01 | schema tests | implementer | F20-T02 |
| F22-T03 | M3 tables (RLS) + Qdrant `agent_memory` collection with tenant filter | NR-02, NR-03 | isolation tests | implementer | F01-T05 |
| F22-T04 | Writer node: guards, provenance, summary labelling, procedural/C4 blocks | NR-04–06, NR-09, NR-11 | poisoning + grounding suites | implementer | F02-T05, F02-T06 |
| F22-T05 | Retention jobs, view/delete API, erasure hook | NR-07 | tests | implementer | F01-T11 |
| F22-T06 | Conversation memory (window + summary) | NR-08 | tests | implementer | T02 |
| F22-T07 | Memory spans | NR-10 | trace test | implementer | F21-T02 |
