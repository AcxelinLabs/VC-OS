# F21 AI Governance, Observability, LLMOps and MLOps — Skills and Evaluation

## Agents
| Step | Owner | Reviewers |
|---|---|---|
| T01 inventory | `vcos-evidence-auditor` | `vcos-architect` |
| T02–T10 | `vcos-implementer` | `vcos-evaluator`, `vcos-tenancy-guard` |
| T11–T14 governance docs | `vcos-scope-steward` | `vcos-evidence-auditor`, human owner |

## Knowledge required
- OpenTelemetry tracing and collector pipelines; generative-AI semantic conventions.
- The chosen LLM-tracing tool (Langfuse present in compose), Prometheus/Grafana/Loki.
- Prompt-versioning and staged-rollout practices; eval frameworks (RAGAS-style scorer in eval service).
- Experiment tracking/model registry (MLflow if chosen); drift metrics.
- NIST AI RMF 1.0 functions; incident-response basics.

## Evaluation suite
| Suite | Pass |
|---|---|
| Span coverage (every model call, decision, node) | 100% |
| Trace content (no prompt/response text by default; no PII) | 0 findings |
| Trace tenancy (tenant A cannot query B's spans) | 0 results |
| CI eval gate (PR with a regressing prompt) | merge blocked |
| Rollback (prompt version) | previous version active in one step |
| Inventory completeness vs. code/config | 0 unlisted agents/prompts/models/tools |
| Lineage (model fit data tenant = model tenant) | 100% |
