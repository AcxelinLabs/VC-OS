# F02 AI Guardrails — Requirements

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G1 not yet approved

## 1. Previous requirements

| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F02-PR-01 | Prompt-injection and PII filtering at the model layer | [claimed: docs/CUSTOMER_PRESENTATION.md Appendix B]; [doc: docs/AWS_DEPLOYMENT.md §9] | Not implemented | [code: grep 2026-11-14, `steering/tech.md`] |
| F02-PR-02 | Every memo claim cites its source document | [doc: docs/CUSTOMER_PRESENTATION.md Slide 4 #7] | Partial — citation builder matches sentences to chunks by token overlap; whether uncited sentences are flagged is `[UNVERIFIED]` | [doc: docs/GAP_ANALYSIS.md §D2] |
| F02-PR-03 | RAG answers always cite the firm's own documents | Slide 4 #3 | Implemented — citations carry document/page/source ref; tenant filter on retrieval | §A7, §E |
| F02-PR-04 | Hallucination/faithfulness measurement | Slide 4 #13 (as "evaluation") | Implemented as offline RAG-quality scoring | §D9 |
| F02-PR-05 | Transparent reasoning for each score | Slide 4 #4 | Implemented (LLM-scored dimensions with reasoning) | §E |
| F02-PR-06 | Data never leaves the VPC (VPC endpoints) | Appendix B | Not implemented — direct Anthropic API | [code: shared/llm/client.py:40] |

## 2. New requirements

| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F02-NR-01 | THE SYSTEM SHALL make every model call (completions and embeddings) through `shared/llm`. | CI check: no `anthropic`, `/api/generate` or `/api/embeddings` calls outside `shared/llm` |
| F02-NR-02 | WHEN a prompt includes content not authored by VC-OS, THE SYSTEM SHALL pass it as delimited untrusted data in the user turn and SHALL NOT place it in the system prompt. | Unit test of prompt builder; static check of call sites |
| F02-NR-03 | WHEN untrusted content contains injection indicators (instructions addressed to the AI, scoring directives, role-play overrides, hidden/zero-width/white-on-white text, encoded instructions), THE SYSTEM SHALL record a finding, continue scoring with rules unchanged, and route the result to human review. | Adversarial set: 0 score changes attributable to injected text; 100% of injected samples flagged |
| F02-NR-04 | WHEN a structured output (score, dimension, severity) is returned, THE SYSTEM SHALL validate type, range and required fields; on failure retry once, then fail closed with no default score. | Unit tests with malformed outputs |
| F02-NR-05 | WHEN AI text states a deal fact, THE SYSTEM SHALL attach a same-tenant citation or label the sentence "unsupported". | Golden-set check: 0 uncited factual sentences presented as supported |
| F02-NR-06 | BEFORE an external model call, THE SYSTEM SHALL detect PII (email, phone, postal address, person name in contact context) and redact what the task does not need. | Detector tests; redaction policy per task type |
| F02-NR-07 | IF content contains government ID numbers, bank/card numbers, or is classified as PHI, THEN THE SYSTEM SHALL quarantine it, exclude it from model calls and indexing, and notify the tenant admin. | Tests with synthetic SSN/card/diagnosis samples: 0 reach a provider |
| F02-NR-08 | THE SYSTEM SHALL NOT write prompt or response bodies containing C3/C4 data to logs; LLM traces SHALL be tenant-tagged and redacted. | Log/trace capture test: 0 PII matches |
| F02-NR-09 | WHEN building model context, THE SYSTEM SHALL drop any item whose `tenant_id` differs from the request tenant and raise a security event. | Canary test: tenant-B canary string never appears in tenant-A prompts or outputs |
| F02-NR-10 | WHEN an agent-runtime workflow calls a service, THE SYSTEM SHALL forward the initiating user's token and SHALL only call endpoints on that workflow type's allow-list. | Tests: disallowed endpoint → blocked + logged |
| F02-NR-11 | Model output SHALL NOT trigger approve, publish, send, delete or external-communication actions without a human checkpoint. | Test: workflow attempting such action pauses (F09) or is blocked |
| F02-NR-12 | THE SYSTEM SHALL audit-log each guard decision {tenant, guard, decision, reason code, model, task type} with no content. | Audit record per decision |
| F02-NR-13 | THE SYSTEM SHALL maintain an adversarial + quality evaluation set and run it on any prompt, model or guard change; release requires thresholds set in SYS-D-03. | CI job output attached to PR |

## 3. Open items
- `[DECISION NEEDED]` Detector technology (deterministic only vs. adding an ML PII/injection classifier) and whether it may run on an external service.
- `[DECISION NEEDED]` Thresholds (SYS-D-03) — set after measuring a baseline with F02-T02.
- `[UNVERIFIED]` What Langfuse currently receives (F02-T01 inventory).
