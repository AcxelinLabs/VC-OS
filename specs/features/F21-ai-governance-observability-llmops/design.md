# F21 AI Governance, Observability, LLMOps and MLOps — Design

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G2 not yet approved

## 1. Architecture
```
services / gateway (F19) / guards (F02) / LangGraph nodes (F20)
   └─ OTel spans (content-free, tenant-tagged) ─► OTel Collector ─┬─► trace store + dashboards (Grafana)
                                                                  ├─► LLM trace UI (Langfuse — present in compose)
                                                                  └─► metrics (Prometheus) / logs (Loki)
prompt registry ─► services load prompt@version
CI: eval suites (eval service + adversarial sets) ─► gate on prompt/model/policy/guard change
MLOps: experiment tracking + model registry ─► F03/F10/F14 models with model cards
governance: inventory generator (reads config/llm/*, agent allow-lists, prompt registry) ─► inventory.md + risk register
```

## 2. Tooling — present vs. candidates

| Area | Present in repo | Candidates (decision needed) | Recommendation for decision |
|---|---|---|---|
| Tracing transport | OTel SDK + Collector [code: shared/utils/tracing.py] [code: docker-compose.infra.yml] | — | keep |
| LLM tracing UI, prompt management | Langfuse container (`llm-tracing` profile), not wired | Langfuse (open source, self-hostable); Arize Phoenix (open source); LangSmith (LangChain's hosted platform) | prefer self-hosted to keep tenant data in VC-OS infrastructure; hosted options need a data-processing review |
| Metrics / logs / dashboards | Prometheus, Loki, Grafana containers | — | keep; add LLM dashboards |
| Eval frameworks | eval service RAGAS-style scorer [doc: docs/GAP_ANALYSIS.md §D9] | RAGAS, DeepEval, promptfoo (prompt and red-team testing) | extend eval service; add one red-team runner |
| Guard tooling (feeds F02) | none | Microsoft Presidio (PII), NVIDIA NeMo Guardrails, Guardrails AI, Llama Guard / Prompt Guard classifiers | decide in F02 open item |
| Policy-as-code | none | in-process rules (F19), Open Policy Agent | start in-process |
| Model gateway | none | in-process (F19), LiteLLM proxy | see F19 design §1 |
| Experiment tracking / registry | none | MLflow (open source) | MLflow, self-hosted |
| Data versioning | none | DVC; registry-stored snapshot references | decide with F10/F16 data sources |
| Governance framework | none | NIST AI RMF 1.0; ISO/IEC 42001 (management-system standard) | map risks to NIST AI RMF first; certification is a business decision |

No tool above is adopted until its decision record is approved (design §5).

## 3. Span schema (content-free)
`vcos.tenant_id, vcos.tenant_class, vcos.persona, vcos.role, vcos.workflow_id, vcos.run_id, vcos.step, vcos.task_type, vcos.data_class, gen_ai.request.model, vcos.routing.decision, vcos.routing.reason, vcos.guard.<name>.decision, gen_ai.usage.input_tokens, gen_ai.usage.output_tokens, vcos.cost_usd, vcos.policy_version, vcos.prompt_id, vcos.prompt_version`
(`gen_ai.*` names follow the OpenTelemetry generative-AI semantic conventions; exact attribute names to be checked against the version adopted `[UNVERIFIED]`.)

## 4. Tenant safety of observability data
Trace and log stores are multi-tenant data stores: queries filter by `vcos.tenant_id`; tenant users see only their tenant; content capture (opt-in) is redacted by F02 and has a retention limit `[DECISION NEEDED: days]`.

## 5. Decision records
Each tool choice is recorded as `specs/features/F21-…/decisions/D-<nn>-<tool>.md` (context, options, choice, consequences, approver). None exist yet.

## 6. Threat model
| Threat | Mitigation |
|---|---|
| PII/PHI or deal content in traces | content-free default; redaction; retention |
| Cross-tenant trace visibility | tenant filter + access control |
| Unreviewed prompt/model change | CI gate + change log (NR-05, NR-15) |
| Model trained on another tenant's data | lineage check (NR-09) |
| Governance drift | generated inventory diffs reviewed at each gate |

## 7. Traceability
NR-01–03 → T02–T04 · NR-04–07 → T05–T08 · NR-08–10 → T09–T10 · NR-11–15 → T11–T14
