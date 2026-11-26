# F19 Model Gateway and Routing — Plan

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G3 not yet approved

| Step | Content | Tasks | Exit check |
|---|---|---|---|
| 0. Decisions | Approve the policy matrix; gateway option (in-process vs LiteLLM); provider list; C3 provider eligibility | human | decisions recorded in requirements §3 |
| 1. Verify | Model ids valid at provider; Ollama models present | F19-T01 | evidence recorded |
| 2. Catalog + engine | catalog, policy file, PolicyEngine with table tests | F19-T02, T03 | all matrix rows tested |
| 3. Gateway | gateway wrapping LLMRouter + audit; secrets | F19-T04, T05, T06 | existing service tests unchanged |
| 4. Embeddings + LangChain | embeddings route; LangChain adapters | F19-T07, T08 | adapter tests |
| 5. CI + truth | model-id check; docs update | F19-T09, T10 | G5, G6 |

**Dependencies:** F02-T03 (GuardedLLM) for the guard hooks; F04 for startup roles (startup rows tested with synthetic tokens until then); F06 consumes the budget hook.
**Rollback:** gateway behind a flag that falls back to the current fixed routing **only** for VC personas with no startup tenants enabled; startup personas fail closed.
