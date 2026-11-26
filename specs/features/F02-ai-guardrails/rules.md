# F02 AI Guardrails — Feature Rules

Adds to `specs/system/rules.md`.

- **F02-R-01** No direct provider SDK or HTTP model endpoint use outside `shared/llm` (Blocker).
- **F02-R-02** System prompts contain only VC-OS-authored text; adding untrusted text to a system prompt is a Blocker.
- **F02-R-03** Scoring rules, weights and rubrics come from code/config (`ScorecardTemplate`), never from model output or document text.
- **F02-R-04** Guard failures fail closed; "best effort" fallbacks that return a score are not allowed.
- **F02-R-05** Adversarial test fixtures are synthetic and stored under `tests/`; they never contain real people's data.
- **F02-R-06** Any prompt, model or guard change attaches the eval-suite output to the PR (R-LLM-03).
- **F02-R-07** Guard audit logs never store prompt or document text — reason codes only.
