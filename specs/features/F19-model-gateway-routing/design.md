# F19 Model Gateway and Routing — Design

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G2 not yet approved

## 1. Components
| Component | Responsibility | Location |
|---|---|---|
| Model catalog | Model entries + classes | `config/llm/models.yaml` |
| Routing policy | Ordered rules → ALLOW/DENY/REQUIRE_APPROVAL; versioned | `config/llm/routing-policy.yaml` |
| PolicyEngine | Pure function `decide(request_ctx) -> Decision`; table-tested. Open Policy Agent (OPA) is a candidate if policies must be shared beyond Python `[DECISION NEEDED]` | `shared/llm/policy.py` |
| ModelGateway | F02 pre-guards → PolicyEngine → provider adapter → F02 post-guards; budget check; audit | `shared/llm/gateway.py` (wraps today's `LLMRouter`) |
| Provider adapters | Ollama HTTP (exists [code: shared/llm/client.py:78-98]), Anthropic SDK (exists), optional OpenAI-compatible endpoint (covers vLLM, LiteLLM proxy) | `shared/llm/providers/` |
| LangChain adapters | `GatewayChatModel(BaseChatModel)`, `GatewayEmbeddings(Embeddings)` | `shared/llm/langchain.py` |
| Secrets | provider keys from env/secret store; BYOK keys per tenant encrypted at rest | `shared/llm/secrets.py` |

Implementation option `[DECISION NEEDED]`: (a) in-process gateway (above), or (b) LiteLLM proxy as a container providing OpenAI-compatible routing, virtual keys and budgets, with VC-OS PolicyEngine in front. (b) adds a container and a network hop; (a) keeps policy and audit in one place.

## 2. Request context
`{tenant_id, tenant_class (vc_firm|startup), plan_tier, tenant_ai_policy (default|self_hosted_only), user_sub, role, persona, task_type, data_class (from F02), workflow_id?, step?, budget_remaining}` — built server-side from the verified token (F01) and tenant settings; never from the client body.

## 3. Proposed policy matrix (for approval — not final)

Model classes: `local-embed` (nomic-embed-text, in use [code: services/rag/app/core/embedder.py:9]), `local-small` (llama3.2, in use [code: shared/llm/client.py:42]), `local-large` (open-weights model on vLLM — not chosen `[DECISION NEEDED]`), `api-small` (Haiku-class), `api-mid` (Sonnet-class), `api-large` (Opus-class).

| Persona / role | Task type | Decision | Model class chain | Basis |
|---|---|---|---|---|
| any | embeddings | ALLOW | local-embed | keeps vectors local; current behaviour |
| any | any with data_class C4 | DENY `C4_PROHIBITED` | — | F02-NR-07 |
| VC `viewer` | any generation task | DENY `ROLE_READ_ONLY` | — | realm role "Read-only access to approved content" [code: infrastructure/keycloak/realm-export.json] |
| VC `analyst`, `partner`, `admin` | extraction, classification, summarize_short | ALLOW | local-small → api-small | current routing |
| VC `analyst`, `partner`, `admin` | analysis, scoring, risk_review, memo_draft | ALLOW | api-mid → local-large | current routing (Sonnet) |
| VC `partner`, `admin` | ic_memo, complex_reasoning | ALLOW | api-large → api-mid | current routing (Opus) |
| VC `analyst` | ic_memo | REQUIRE_APPROVAL `PARTNER_SIGNOFF` | api-large | proposal — partners approve memos [code: realm role "partner: Approve memos"] |
| VC tenant with `self_hosted_only` | any | ALLOW only local-* | local-small / local-large; DENY if none capable | F19-NR-06 |
| Startup Free | deck_review, improvement_memo | ALLOW within quota | api-small → local-small | Slide 14 Free: "3 deck reviews / month" |
| Startup Free | practice_mode, financial_check, comparables | DENY `PLAN_REQUIRED` | — | Slide 14: these are Pro features |
| Startup Pro | deck_review, improvement_memo, practice_mode, financial_check | ALLOW | api-mid → api-small | Slide 14 Pro |
| Startup any | VC-only tasks (ic_memo, portfolio, approvals) | DENY `PERSONA_FORBIDDEN` | — | [doc: docs/AWS_DEPLOYMENT.md §7] |
| Platform operator | eval runs on synthetic data | ALLOW | any active model | F21 evaluation |
| any | unmatched | DENY `NO_RULE` | — | F19-NR-03 |

## 4. Flow
```
caller → ModelGateway.complete(task, parts, ctx)
  → F02 pre-guards (sets data_class, redactions, flags)
  → PolicyEngine.decide(ctx)  ──DENY──► GatewayDenied(reason) → 403 / step fails closed
                               ──REQUIRE_APPROVAL──► F09 checkpoint
                               ──ALLOW(chain)──► budget check (F06) → adapter(chain[0]) → on error next in chain
  → F02 post-guards → audit {decision, model, policy_version} + OTel span (F21)
```

## 5. Threat model
| Threat | Mitigation | Req |
|---|---|---|
| Privilege escalation via task-type spoofing | task type set by server code path, not by client input | NR-02, NR-04 |
| Data sent to a disallowed provider | data-class filter on catalog; fallbacks re-checked | NR-05, NR-08 |
| Key leakage | server-side secrets; scans of logs/traces | NR-09 |
| BYOK cross-use | key bound to tenant id; isolation test | NR-10 |
| Silent model change | catalog versioned; CI id check; F21 change control | NR-14 |
| Budget exhaustion / cost abuse | per-tenant budgets; deny/downgrade | NR-07 |

## 6. Traceability
NR-01 → catalog (T02) · NR-02–08 → PolicyEngine + gateway (T03–T05) · NR-09–10 → secrets (T06) · NR-11 → audit (T04) · NR-12 → embeddings route (T07) · NR-13 → LangChain adapters (T08) · NR-14 → CI check (T09)
