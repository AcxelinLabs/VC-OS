# F21 AI Governance, Observability, LLMOps and MLOps — Tasks

**Status:** Draft v0.1 (2026-11-14) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F21-T00 | Decision records for tracing UI, eval tools, policy engine, gateway, MLOps, data versioning | all | approved records in `decisions/` | human | — |
| F21-T01 | Inventory current observability config and what services log | PR-01 | evidence table | evidence-auditor | — |
| F21-T02 | Span schema + helper in `shared/utils/tracing.py` | NR-01, NR-02 | span tests | implementer | T00 |
| F21-T03 | Emit spans from gateway, guards, agent nodes | NR-01 | coverage test | implementer | T02, F19-T04, F02-T03 |
| F21-T04 | Dashboards + alerts (guard flags, denies, cost, security events) | NR-03 | alert test | implementer | T03 |
| F21-T05 | Prompt registry + loader | NR-04 | loader tests | implementer | T00 |
| F21-T06 | Migrate inline prompts to the registry | NR-04 | CI check: no inline production prompts | implementer | T05 |
| F21-T07 | CI eval gate for prompt/model/policy/guard changes | NR-05 | blocked-PR demo | implementer | F02-T11, SYS-T01 |
| F21-T08 | Staged rollout + rollback; production sampling per tenant | NR-06, NR-07 | rollout/rollback + monitoring tests | implementer | T05 |
| F21-T09 | Experiment tracking + model registry; model cards | NR-08, NR-09 | registry entry for F03 model; lineage check | implementer | T00, F03-T06 |
| F21-T10 | Drift monitoring jobs | NR-10 | drift job test | implementer | T09 |
| F21-T11 | AI inventory generator | NR-11 | CI build + diff | implementer | F19-T02, F20-T06, T05 |
| F21-T12 | AI risk register (NIST AI RMF mapping) | NR-12 | owner review record | scope-steward | T11 |
| F21-T13 | Capability cards (intended use, limits) | NR-13 | evidence-auditor pass | scope-steward | T11 |
| F21-T14 | AI incident process + change log | NR-14, NR-15 | process doc + tabletop record | scope-steward | — |
