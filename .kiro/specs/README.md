# Kiro specs index — VC-OS

Canonical specs live in `specs/features/F<nn>-<name>/` (single source of truth, so nothing here can drift). Each folder contains Kiro's three spec files plus four VC-OS additions:

| Kiro file | VC-OS file | Extra VC-OS files |
|---|---|---|
| `requirements.md` | `specs/features/F<nn>-*/requirements.md` | `scope.md` |
| `design.md` | `specs/features/F<nn>-*/design.md` | `plan.md`, `rules.md`, `skill.md` |
| `tasks.md` | `specs/features/F<nn>-*/tasks.md` | — |

Method: `docs/SPEC_DRIVEN_DEVELOPMENT.md`. Registry with phases, dependencies and current code status: `specs/features/_registry.md`.

| ID | Feature | Spec folder |
|---|---|---|
| F01 | Tenant isolation | `specs/features/F01-tenant-isolation/` |
| F02 | AI guardrails | `specs/features/F02-ai-guardrails/` |
| F03 | Deal-outcome tracking | `specs/features/F03-deal-outcome-tracking/` |
| F04 | Startup identity + frontend | `specs/features/F04-startup-identity-frontend/` |
| F05 | Improvement memo | `specs/features/F05-improvement-memo/` |
| F06 | Quota + billing hook | `specs/features/F06-quota-billing/` |
| F07 | Memo approval + export | `specs/features/F07-memo-approval-export/` |
| F08 | Audit trail + notifications | `specs/features/F08-audit-trail-notifications/` |
| F09 | Agent human checkpoints | `specs/features/F09-agent-human-checkpoints/` |
| F10 | Financial stage benchmarks | `specs/features/F10-financial-stage-benchmarks/` |
| F11 | Connectors + OCR | `specs/features/F11-ingestion-connectors-ocr/` |
| F12 | Market-intel signals | `specs/features/F12-market-intel-signals/` |
| F13 | Continuous risk scanning | `specs/features/F13-risk-continuous-scanning/` |
| F14 | Investor-fit suggestions, public data only (re-scoped 2026-11-23) | `specs/features/F14-warm-intro-matcher/` |
| F15 | Practice mode | `specs/features/F15-practice-mode/` |
| F16 | Comparables reference data | `specs/features/F16-comparables-reference-data/` |
| F17 | Local Docker verification | `specs/features/F17-local-docker-verification/` |
| F18 | AWS migration | `specs/features/F18-aws-migration/` |
| F19 | Model gateway + routing | `specs/features/F19-model-gateway-routing/` |
| F20 | LangGraph agent orchestration | `specs/features/F20-langgraph-agent-orchestration/` |
| F21 | Governance, observability, LLMOps/MLOps | `specs/features/F21-ai-governance-observability-llmops/` |
| F22 | Agent memory | `specs/features/F22-agent-memory/` |
| F23 | Investor outreach assistant | `specs/features/F23-investor-outreach-assistant/` |
| F24 | Report export + data-room pack (founder sends it; re-scoped 2026-11-23) | `specs/features/F24-shareable-reports-deal-room/` |
| F25 | Batch / cohort screening | `specs/features/F25-batch-cohort-screening/` |
| F26 | Cross-document consistency | `specs/features/F26-cross-document-consistency/` |
| F27 | Document types + chunking | `specs/features/F27-document-types-chunking/` |
| F28 | Web research agent | `specs/features/F28-web-research-agent/` |
| F29 | Multi-tenant admin console | `specs/features/F29-admin-console/` |
| F30 | Fund policy documents | `specs/features/F30-fund-policy-documents/` |
| F31 | Founder ↔ VC exchange outside VC-OS (manual upload, feedback e-mail) | `specs/features/F31-founder-vc-exchange-outside-vcos/` |

## Generated Kiro folders
`.kiro/specs/system/` (from `specs/system/`) and each `.kiro/specs/F<nn>-<name>/` folder contain `requirements.md`, `design.md` and a Kiro checkbox `tasks.md`, **generated** from the canonical files by `tools/sdd/gen_kiro_specs.py` — as of 2026-11-15: system (12 tasks) + 26 features (204 tasks) = 216 tasks. Do not edit them here:
- edit `specs/system/…` or `specs/features/F<nn>-*/…`, then run `make kiro-specs` (or `python tools/sdd/gen_kiro_specs.py`);
- `make kiro-specs-check` exits non-zero if any generated file is stale — intended for CI (SYS-T01).

A checkbox is ticked only when the canonical task is recorded as Done with evidence; all 216 are unticked today because no task has been implemented. Task numbers follow the row order of the canonical table, which is kept in ID order.
