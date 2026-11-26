# F22 Agent Memory — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

## 1. Components
| Component | Design |
|---|---|
| Memory service API | `shared/memory/` — `MemoryStore.get/put/search/delete(namespace, …)` wrapping the LangGraph store interface so F20 graphs and plain services use one API |
| M1 Working | LangGraph state + Postgres checkpointer (F20-NR-06) |
| M2 Conversation | `agent_conversation_turn` (tenant_id, session_id, user_sub, role, content_ref, created_at) + `agent_conversation_summary`; window N turns `[DECISION NEEDED]` |
| M3 Long-term | `agent_memory_item` (tenant_id, namespace, kind, value JSON, provenance JSON, expires_at) in Postgres with RLS + Qdrant collection `agent_memory` (vector + `tenant_id` payload, required filter) |
| M4 Episodic | read-only SQL views over execution traces, F08 decisions, F03 outcomes — no copies |
| M5 Entity | existing Neo4j graph via entity service APIs (tenant-scoped) |
| M6 Procedural | F21 prompt registry, F19 policy, F20 allow-lists (read-only to agents) |
| Writer node | the only path for M3 writes: F02 guards → provenance → store |

## 2. Namespaces
`(tenant_id, "tenant", kind)` shared within a firm (e.g. thesis preferences set by partners) · `(tenant_id, "user:<sub>", kind)` personal (e.g. an analyst's saved notes) · `(tenant_id, "agent:<name>", kind)` agent-specific learnings (e.g. which sources were unreachable) · startup sandboxes use their `startup-sandbox:<id>` tenant id, so they can never share a namespace with a firm.

## 3. Threat model
| Threat | Mitigation |
|---|---|
| Cross-tenant recall | tenant-first namespace + RLS + Qdrant filter (NR-01–03) |
| Memory poisoning (injected deck text becomes a "fact" or instruction) | guard on write, source labels, never in system prompt (NR-04, 05) |
| Hallucinated memories | facts require citations; summaries labelled (NR-06) |
| PII accumulation | minimisation on write, retention, deletion (NR-04, 07) |
| Self-modifying agents | procedural memory read-only (NR-09) |

## 4. Traceability
NR-01–03 → T02, T03 · NR-04–06, 11 → T04 · NR-07 → T05 · NR-08 → T06 · NR-09 → T04 · NR-10 → T07
