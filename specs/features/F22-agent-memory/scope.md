# F22 Agent Memory — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P1 (with F20)

## Problem
VC-OS agents have no memory beyond a single workflow run: agent-runtime stores workflow, agent and execution-trace records and keeps an in-memory tool registry, but has no conversation, long-term or semantic memory store [code: services/agent-runtime/app/models/{workflow,agent,execution_trace}.py] [code: services/agent-runtime/app/core/tool_registry.py:66] [code: grep "memory|history|BaseStore" in agent-runtime 2026-11-15]. Customer materials promise "institutional memory that doesn't leave when people do" [claimed: docs/CUSTOMER_PRESENTATION.md Slide 4 #2]; today that rests on the RAG index and the entity graph, both of which exist [doc: docs/GAP_ANALYSIS.md §E]. Startup chat agents (F15 practice mode, deck coach) need conversation memory.

## Memory types in scope
| Type | What it holds | Store (existing engines only) |
|---|---|---|
| M1 Working | state of one run (thread) | LangGraph state + Postgres checkpointer (F20) |
| M2 Conversation | chat turns of a session (practice, coach) | Postgres, windowed + summarised |
| M3 Long-term semantic | explicitly saved facts/preferences with provenance | LangGraph store interface on Postgres + Qdrant vectors |
| M4 Episodic | past runs, decisions, outcomes | read-only views over execution traces, F08 decisions, F03 outcomes |
| M5 Entity / graph | companies, founders, investors, relations | Neo4j (existing) |
| M6 Procedural | prompts, rubrics, policies, tool allow-lists | versioned config/registries (F19, F20, F21) — **never written by agents** |
| Cache (not memory) | embeddings, transient lookups | Redis, tenant-prefixed, short TTL |

## Out of scope
Cross-tenant or cross-persona shared memory; agents rewriting their own prompts or policies; memory used to train models (F21-NR-09).

## Acceptance gate (G5)
Namespace isolation tests (tenant, persona, user), memory-poisoning tests, deletion/retention tests, provenance coverage.
