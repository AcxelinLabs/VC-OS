# F15 Practice Mode — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

| Component | Design |
|---|---|
| Agent | `practice-interviewer` LangGraph graph (F20): ask → receive answer → guard → score → feedback → next / end; persona startup |
| Context | founder's parsed deck summary (own sandbox) + curated category list (platform config) |
| Rubric | versioned rubric in the F21 prompt/rubric registry; per-answer criteria + explanation |
| Model | F19 task `practice_mode`, Pro-only rule |
| Storage | `practice_session` (tenant_id, turns refs, scores) with RLS; retention job; delete endpoint |
| UI | chat page in startup app (F04) |

**Threats:** injection via answers (NR-05), cross-tenant context (NR-02), impersonation (NR-04), runaway cost (NR-07).

**Traceability:** NR-01, 07 → T02 · NR-02 → T03 · NR-03 → T04 · NR-04, 05 → T05 · NR-06 → T06 · UI → T07
