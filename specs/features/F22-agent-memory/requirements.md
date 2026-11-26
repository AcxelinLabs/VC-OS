# F22 Agent Memory — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F22-PR-01 | Institutional memory that survives staff changes | [claimed: docs/CUSTOMER_PRESENTATION.md Slide 4 #2, Slide 6 #4] | Partial — RAG index + entity graph exist; no agent memory | [doc: docs/GAP_ANALYSIS.md §E] |
| F22-PR-02 | Execution trace per workflow step | Slide 4 #11 | Implemented | [code: services/agent-runtime/app/models/execution_trace.py] |
| F22-PR-03 | Conversational practice agent | Slide 8 #7 | Not built | F15 |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F22-NR-01 | THE SYSTEM SHALL key every memory item by a namespace beginning with `tenant_id`, followed by scope (`tenant`, `user:<sub>`, `agent:<name>`) and kind. | Namespace schema test |
| F22-NR-02 | WHEN an agent reads memory, THE SYSTEM SHALL return only items in the run's tenant namespace (and the user's own namespace for user-scoped items), enforced by RLS and vector filters. | Cross-tenant and cross-user recall tests: 0 items |
| F22-NR-03 | THE SYSTEM SHALL keep VC-firm and startup-sandbox memory separate; no agent SHALL read memory of another persona's tenant. | Persona tests |
| F22-NR-04 | WHEN an agent writes long-term memory (M3), THE SYSTEM SHALL pass the item through F02 guards (data class, PII minimisation, injection scan) and store provenance {source type, source id, created_by agent/user, created_at}. | Write-path tests; provenance coverage 100% |
| F22-NR-05 | Content derived from untrusted documents SHALL be stored as data labelled with its source and SHALL never be inserted into system prompts or treated as instructions. | Memory-poisoning suite |
| F22-NR-06 | THE SYSTEM SHALL label model-generated summaries as summaries and SHALL NOT store unsupported claims as facts; facts require a citation to a same-tenant source. | Grounding test on memory writes |
| F22-NR-07 | THE SYSTEM SHALL apply retention per memory type `[DECISION NEEDED: periods]` and SHALL let authorised users view and delete memory items; tenant erasure (F01-NR-13) SHALL remove all memory. | Retention + deletion tests |
| F22-NR-08 | Conversation memory (M2) SHALL keep a bounded window and a running summary per session. | Window/summary tests |
| F22-NR-09 | Agents SHALL NOT write procedural memory (prompts, rubrics, policies, tool lists) at runtime. | Write attempt blocked |
| F22-NR-10 | Memory reads and writes SHALL emit content-free spans (F21) with namespace and item counts. | Trace test |
| F22-NR-11 | THE SYSTEM SHALL NOT store C4 data in any memory type. | C4 fixture test |
