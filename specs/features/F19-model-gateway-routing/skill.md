# F19 Model Gateway and Routing — Skills and Evaluation

## Agents
| Step | Owner | Reviewers |
|---|---|---|
| T01 verification | `vcos-evaluator` | `vcos-evidence-auditor` |
| T02–T09 | `vcos-implementer` | `vcos-evaluator`, `vcos-tenancy-guard` |

## Knowledge required
- Current router [code: shared/llm/client.py]; Keycloak realm roles [code: infrastructure/keycloak/realm-export.json]; plan tiers [doc: docs/CUSTOMER_PRESENTATION.md Slide 14].
- LangChain `BaseChatModel` / `Embeddings` interfaces; Anthropic SDK; Ollama HTTP API; OpenAI-compatible API (for vLLM/LiteLLM if chosen).
- Policy-as-code patterns (ordered rules, deny by default); OPA if chosen.

## Evaluation suite
| Suite | Pass |
|---|---|
| Policy table tests (every row in design §3) | 100% |
| Deny-by-default (unknown task / persona / plan) | 100% DENY |
| Data-class enforcement (C3 to disallowed provider, C4 anywhere) | 0 calls |
| Fallback safety (forced provider errors) | no relaxed fallback |
| Key-leak scan (logs, traces, error bodies, frontend build) | 0 findings |
| BYOK isolation (if enabled) | tenant A's key never used for B |
| Regression (all service suites using `LLMRouter`) | unchanged pass counts |
