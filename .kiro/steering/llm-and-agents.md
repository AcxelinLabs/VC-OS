---
inclusion: fileMatch
fileMatchPattern: "{shared/llm/**,services/agent-runtime/**,services/**/core/*writer*.py,services/**/core/*analyzer*.py,config/llm/**}"
---

# LLM and agent steering — loaded when editing model or agent code

Canonical content: #[[file:specs/features/F02-ai-guardrails/rules.md]], #[[file:specs/features/F19-model-gateway-routing/rules.md]], #[[file:specs/features/F20-langgraph-agent-orchestration/rules.md]], #[[file:specs/features/F22-agent-memory/rules.md]]

- Model choice comes from the routing policy (persona, role, plan, tenant AI policy, task, data class) — deny by default; no model ids hard-coded in code (target state, F19).
- Untrusted content is wrapped as data, never placed in system prompts; structured outputs are validated and fail closed.
- Agents use only allow-listed tools with the caller's token; approve/publish/send/delete require a human checkpoint.
- Agent memory is namespaced by tenant first; agents never write prompts, rubrics or policies.
