# F21 AI Governance, Observability, LLMOps and MLOps — Plan

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G3 not yet approved

| Step | Content | Tasks | Exit check |
|---|---|---|---|
| 0. Decisions | tool decision records for each area in design §2 | F21-T00 (human) | approved records |
| 1. Inventory current | Prometheus/Grafana/Loki/OTel config contents; what is logged today | F21-T01 | evidence table |
| 2. Observability (P0) | span schema, LLM spans in gateway/guards, Langfuse wiring (if chosen), dashboards + alerts | F21-T02–T04 | coverage + content tests |
| 3. LLMOps (P1) | prompt registry, prompt migration, eval gate in CI, staged rollout, production sampling | F21-T05–T08 | blocked-PR demo; rollback test |
| 4. MLOps (P1) | MLflow (if chosen) tracking/registry; drift jobs | F21-T09, T10 | registry entries for F03 model |
| 5. Governance (P1) | inventory generator, risk register, capability cards, incident process, change log | F21-T11–T14 | owner review records |

**Dependencies:** F02 (guard decisions to trace), F19 (routing decisions), F20 (agent nodes), SYS-T01 (CI).
**Rollback:** observability is additive; disabling exporters never disables guards or routing.
