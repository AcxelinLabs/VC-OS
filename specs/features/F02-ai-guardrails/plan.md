# F02 AI Guardrails — Plan

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G3 not yet approved

| Step | Content | Tasks | Exit check |
|---|---|---|---|
| 1. Inventory + baseline | Every model call site, what is logged/traced, current behaviour on adversarial samples | F02-T01, T02 | Baseline numbers recorded (no thresholds before this) |
| 2. Chokepoint | `GuardedLLM` with audit; migrate call sites incl. embeddings; CI check | F02-T03, T04 | CI check finds 0 bypasses |
| 3. Input guards | classification, PII redaction, C4 quarantine, injection detection, wrapping | F02-T05, T06 | detector tests green |
| 4. Output guards | schema/bounds, grounding, leakage | F02-T07, T08, T09 | tests green |
| 5. Agent guard | allow-lists, token forwarding, privileged-action block | F02-T10 | tests green |
| 6. Eval gate | adversarial + quality suite in CI with thresholds from SYS-D-03 | F02-T11 | G5 |
| 7. Truth | update GAP_ANALYSIS, Appendix B claim status | F02-T12 | G6 |

**Dependency:** F02-T08 (tenant check on context) needs F01-T03. Steps 1–3 can run in parallel with F01.
**Rollback:** guards are feature-flagged per guard; disabling one is logged and time-boxed `[DECISION NEEDED: permitted at all in production?]`. Fail-closed defaults stay on.
