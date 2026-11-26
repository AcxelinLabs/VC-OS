# F09 Agent Human Checkpoints — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

| Component | Design (LangGraph path, F20) |
|---|---|
| Checkpoint policy | `config/agents/checkpoints.yaml`: workflow → steps → required role, timeout |
| Pause | node calls `interrupt(payload)`; checkpointer persists state (tenant-scoped, F20-NR-06) |
| Request | publish `ApprovalRequestedEvent` (workflow_id, item_type, entity_id, required_role) [code: shared/events/schemas.py:52-59] → approval service creates review item |
| Resume | approval decided event → agent-runtime validates tenant + role → `Command(resume=decision)` |
| Timeout | scheduled check → escalate → terminate |

Fallback design (if F20 not approved): `pending_approval` status on the bespoke `Workflow` row, step index persisted, resume endpoint `POST /v1/workflows/{id}/resume`.

**Threats:** resume by wrong tenant/role (NR-07), replayed decisions (idempotent on review-item id), stuck runs (timeouts).

**Traceability:** NR-01 → T02 · NR-02 → T03 · NR-03, 04, 07 → T04 · NR-05 → T05 · NR-06 → T06
