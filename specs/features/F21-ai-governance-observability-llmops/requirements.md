# F21 AI Governance, Observability, LLMOps and MLOps — Requirements

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G1 not yet approved

## 1. Previous requirements

| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F21-PR-01 | Logs, metrics, distributed tracing, dashboards, alerting | [doc: docs/AWS_DEPLOYMENT.md §11] | Partial — OTel tracer setup + local Prometheus/Grafana/Loki containers; alerting not configured `[UNVERIFIED]` | [code: shared/utils/tracing.py:12-25] [code: docker-compose.infra.yml] |
| F21-PR-02 | LLM trace inspection with Langfuse | AWS_DEPLOYMENT §11, §16 | Not implemented — container only | [code: grep 2026-11-14] |
| F21-PR-03 | Model performance dashboards, A/B scoring | [doc: docs/CUSTOMER_PRESENTATION.md Slide 4 #13] | Not implemented | [doc: docs/GAP_ANALYSIS.md §D9] |
| F21-PR-04 | Cost and latency tracking per model | eval service | Implemented (`/v1/metrics/summary`) | §D9 |
| F21-PR-05 | SOC 2-ready audit trail, encryption, RBAC | Slide Appendix B | `[claimed]` — partial (RBAC/ABAC + IAM audit log exist; no SOC 2 audit) | §A5 |

## 2. New requirements

### Observability
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F21-NR-01 | WHEN a model call, routing decision, guard decision or agent node executes, THE SYSTEM SHALL emit an OTel span with tenant_id, service, workflow/run id, task type, model id, decision/reason codes, tokens, cost and latency. | Span-coverage test |
| F21-NR-02 | Spans and LLM traces SHALL NOT contain prompt or response text by default; content capture SHALL be opt-in per tenant, redacted by F02, and visible only to that tenant's authorised users and platform operators. | Trace-content test; access test |
| F21-NR-03 | THE SYSTEM SHALL provide dashboards and alerts for: guard flag rate, deny rate, error rate, latency, cost per tenant, budget exhaustion, cross-tenant security events. | Dashboard definitions in repo; alert test |

### LLMOps
| ID | Requirement | Acceptance criterion |
|---|---|---|
| F21-NR-04 | THE SYSTEM SHALL store every production prompt in a registry with id, version, owner, task type, linked eval results and change history; services SHALL load prompts by id and version. | No inline production prompts (CI check after migration) |
| F21-NR-05 | WHEN a prompt, model, routing policy or guard changes, THE SYSTEM's CI SHALL run the evaluation suites (F02-NR-13 adversarial, quality golden sets) and block merge below thresholds (SYS-D-03). | Blocked PR demo |
| F21-NR-06 | THE SYSTEM SHALL roll out prompt/model changes in stages (synthetic tenant → opted-in tenants → all), with one-step rollback to the previous version. | Rollout + rollback test |
| F21-NR-07 | THE SYSTEM SHALL sample production outputs for automated quality scoring (faithfulness, groundedness) within each tenant only, and alert on regression. | Monitoring job test |

### MLOps
| ID | Requirement | Acceptance criterion |
|---|---|---|
| F21-NR-08 | THE SYSTEM SHALL track experiments and register versions of non-LLM models (F03 correlations, F10 benchmarks, F14 ranking) with parameters, data snapshot reference, metrics and a model card. | Registry entry per model |
| F21-NR-09 | THE SYSTEM SHALL NOT train, fit or evaluate a model used for tenant A on tenant B's data; there is no aggregate scheme (SYS-D-01 resolved 2026-11-23). | Lineage check |
| F21-NR-10 | THE SYSTEM SHALL monitor input and output drift for registered models and alert on threshold breach. | Drift job test |

### Governance
| ID | Requirement | Acceptance criterion |
|---|---|---|
| F21-NR-11 | THE SYSTEM SHALL generate an AI inventory from config and code: agents, tools and allow-lists (F20), prompts (NR-04), models (F19 catalog), policies (F19, F02), data sources, owners. | Inventory build in CI; diff on change |
| F21-NR-12 | THE SYSTEM SHALL maintain an AI risk register mapped to the NIST AI RMF functions (Govern, Map, Measure, Manage), reviewed at each phase gate. | Register file + review record |
| F21-NR-13 | THE SYSTEM SHALL document intended use and limitations for each AI capability (scores are advisory; humans decide investments). | Capability cards reviewed by evidence-auditor |
| F21-NR-14 | THE SYSTEM SHALL define an AI incident process (cross-tenant leak, successful injection, PII/PHI exposure, harmful output) with severity, owner, response time and post-incident review. | Process doc + tabletop exercise record |
| F21-NR-15 | THE SYSTEM SHALL record every production change to models, prompts, policies, guards, agents or tools with approver and linked evidence. | Change log check |

## 3. Open items
- `[DECISION NEEDED]` Tool choices (design §2).
- `[DECISION NEEDED]` Legal classification of VC-OS scoring under the EU AI Act and other regimes — engineering cannot decide this.
- `[UNVERIFIED]` Current Prometheus/Grafana/Loki configuration contents (F21-T01).
