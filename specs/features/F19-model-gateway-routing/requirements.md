# F19 Model Gateway and Routing — Requirements

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G1 not yet approved

## 1. Previous requirements

| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F19-PR-01 | Route extraction/classification to a local model, analysis to Sonnet, complex/IC memo to Opus | [doc: docs/AWS_DEPLOYMENT.md §9] | Implemented as fixed task-type routing | [code: shared/llm/client.py:24-25, 52-59] [test: shared/tests/test_llm_router.py → 5 passed, 1 failed (fixture bug), docs/testing/TEST_RESULTS.md §2.1] |
| F19-PR-02 | Bedrock model map by task (`MODEL_BY_TASK`) | AWS_DEPLOYMENT §13.3 | Not implemented (target) | [doc: docs/GAP_ANALYSIS.md §A9] |
| F19-PR-03 | No-GPU option routing the cheap tier to the cloud | [doc: docs/deployment/ARCHITECTURE_CHANGES.md §3.2] | Implemented (`LLM_LOCAL_PROVIDER`, `ANTHROPIC_CHEAP_MODEL`); embeddings still local | [code: shared/llm/client.py:52-55] |
| F19-PR-04 | Startup tier gets a reduced feature set; Pro adds practice mode and financial check | [doc: docs/CUSTOMER_PRESENTATION.md Slide 14] [doc: docs/AWS_DEPLOYMENT.md §7] | Not implemented | §B |
| F19-PR-05 | Per-model cost accounting | eval cost tracker | Implemented for `claude-opus-4-6`, `claude-sonnet-4-6`, `claude-haiku-3-5` (prices `[UNVERIFIED]`); not for the current cheap-tier id | [code: services/eval/app/core/cost_tracker.py:24-26] |

## 2. New requirements

| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F19-NR-01 | THE SYSTEM SHALL read model definitions only from a catalog file {id, provider, license: open-source/commercial, hosting: self-hosted/api, class, capabilities, max_context, allowed_data_classes, residency, price, status}. Code SHALL NOT contain model ids. | CI grep: no model-id literals outside the catalog |
| F19-NR-02 | WHEN a model is requested, THE SYSTEM SHALL evaluate the routing policy with {persona, role, plan_tier, tenant_ai_policy, task_type, data_class, workflow_id, step, budget_remaining} and return ALLOW(model chain), DENY(reason) or REQUIRE_APPROVAL(reason). | Policy unit tests per row of design §3 |
| F19-NR-03 | IF no policy rule matches, THEN THE SYSTEM SHALL DENY. | Deny-by-default test |
| F19-NR-04 | WHEN the caller's role lacks permission for the task (e.g. `viewer` requesting generation, a startup user requesting a VC-only task), THE SYSTEM SHALL DENY with HTTP 403 and a reason code, without calling any model. | Permission matrix tests |
| F19-NR-05 | THE SYSTEM SHALL only route a request to models whose `allowed_data_classes` include the request's data class (from F02 classification); C4 SHALL always be denied. | Data-class tests |
| F19-NR-06 | WHERE a tenant's AI policy is `self_hosted_only`, THE SYSTEM SHALL route only to self-hosted open-source models, and SHALL DENY tasks no such model can serve. | Tenant-policy tests |
| F19-NR-07 | WHEN a tenant or user exceeds its plan's model budget or quota, THE SYSTEM SHALL DENY or downgrade according to policy, and report the reason. | Budget tests (F06 uses this) |
| F19-NR-08 | IF the chosen model fails or times out, THEN THE SYSTEM SHALL try only fallbacks that the same policy evaluation allowed, and SHALL never fall back to a less restrictive hosting or data-class model. | Fallback tests |
| F19-NR-09 | THE SYSTEM SHALL hold provider API keys only in server-side secret storage, SHALL never include them in prompts, logs, traces, errors or client responses, and SHALL support key rotation without code change. | Key-leak scan; rotation test |
| F19-NR-10 | WHERE a tenant supplies its own API key (BYOK), THE SYSTEM SHALL use it only for that tenant's requests. `[DECISION NEEDED: offer BYOK?]` | Isolation test |
| F19-NR-11 | THE SYSTEM SHALL record every decision {tenant, persona, role, task, data_class, decision, model, reason, policy_version} with no content. | Audit record test |
| F19-NR-12 | THE SYSTEM SHALL route embeddings through the gateway; changing the embedding model SHALL require a re-index plan because stored vectors are model-specific (current dimension 768 [code: services/rag/app/core/embedder.py:11]). | Embedding route test; catalog flag `reindex_required` |
| F19-NR-13 | THE SYSTEM SHALL expose the gateway as LangChain chat-model and embeddings interfaces for F20, carrying the request context. | Adapter tests with a LangGraph node |
| F19-NR-14 | WHEN a catalog model id is added or changed, THE SYSTEM's CI SHALL verify it against the provider's model list (or the local Ollama/vLLM model list) before release. | CI check |
| F19-NR-15 | Among models the policy allows, THE SYSTEM SHALL choose the lowest-cost model whose recorded eval score for the request's task type is at or above that task type's quality floor (catalog field `quality[task_type]`, floor in the routing policy). (Rule R-LLM-04, added 2026-11-15.) | Selection tests: cheapest-above-floor chosen; a cheaper below-floor model never chosen |
| F19-NR-16 | WHEN a budget or quota limit applies, THE SYSTEM SHALL only downgrade to models that also meet the floor; IF none exists, THEN it SHALL DENY or queue with reason code `quality_floor_unmet_within_budget`. (R-LLM-05) | Budget-downgrade tests |
| F19-NR-17 | IF a response fails schema validation, grounding or the task's acceptance check, THEN THE SYSTEM SHALL retry once on the next tier allowed by the same policy evaluation and record the escalation. (R-LLM-05) | Escalation tests; escalation rate in audit |
| F19-NR-18 | THE SYSTEM SHALL apply per-task token budgets (`max_input_tokens`, `max_tokens`, retrieved-context budget), use provider prompt caching for stable system prompts/tool definitions where supported, and route non-interactive bulk task types to batch APIs where the provider offers them. (R-LLM-06) | Budget tests; cache-hit tokens recorded on repeated calls; batch path test |
| F19-NR-19 | THE SYSTEM SHALL record per call: tenant, task type, model, input/output/cached tokens, cost, latency, escalation flag, policy version — never prompt or response content. (R-LLM-07) | Usage-record test; content-absence test |

## 3. Open items
- `[DECISION NEEDED]` Final persona × task × model-class matrix (design §3 is a proposal).
- `[DECISION NEEDED]` Which extra providers/open-weights models (if any) to add; whether to use LiteLLM as the gateway implementation.
- `[DECISION NEEDED]` Which providers may receive C3 (personal) data — depends on data-processing agreements, none of which exist in the repo `[UNVERIFIED]`.
- `[UNVERIFIED]` Whether `claude-sonnet-4-6` and `claude-opus-4-6` are valid ids at the provider (F19-T01).

## 4. Owner decisions (2026-11-19)
| Open item | Decision |
|---|---|
| Gateway implementation | **In-process gateway** in `shared/llm` (catalog + PolicyEngine + selector in front of the existing router); no LiteLLM container. |
| Policy matrix (design §3) | **Approved as proposed** as the starting policy (startup rows apply once F04 exists). |
| Providers allowed to receive C3 (personal) data | **Local models only.** A request whose untrusted content is classified C3 by the F02 guard is routed only to self-hosted models; if none meets the task's quality floor, it is DENIED with a reason (R-LLM-05: quality is not traded away). C4 stays denied everywhere. |
| BYOK (F19-NR-10) | **Not now** — one platform key from `.env`; NR-10 deferred. |
| `local-large` (vLLM open-weights model) | Not chosen — class not in the catalog until a model is selected. |

## 5. Added requirement (owner, 2026-11-19)
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F19-NR-20 | THE SYSTEM SHALL calculate, per tenant and per ISO week, the cost of commercial model calls (input, output and cached tokens × catalog prices) and of paid agent tools (web searches × provider price), and SHALL report it to that tenant's admins in the product (usage page + dashboard) and as platform totals in Grafana (no tenant ids in metric labels). Usage records carry no prompt, response or document content. | Usage records from real calls; weekly report per tenant equals the sum of its records; another tenant's usage never visible (RLS); admin-only API (403 for others); UI tests; Grafana panel |
