# System Plan — phases, gates and sequencing

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G3 not yet approved. Priorities are *proposed* and need the product owner's approval. No effort estimates are given beyond those already in `docs/CUSTOMER_PRESENTATION.md` Slide 12; feature plans size their own tasks.

## 1. Phases

| Phase | Goal | Features / tasks | Exit gate |
|---|---|---|---|
| **P0 Foundations** | Safe to build on | SYS-T01–T06 (CI, test fixes, local stack proof), **F01** tenant isolation, **F02** AI guardrails, **F19** model gateway + routing policy, **F21** observability part, **F17** deployment verification | G5 for F01, F02, F19; CI green |
| **P1 Truth + gap closure** | Marketed features become real | **F27-T01–T04** (unbreak ingestion → RAG indexing), **F20** LangGraph orchestration, **F22** agent memory, **F21** LLMOps/MLOps/governance, **F03** outcomes, F07 memo approval, F08 audit trail + notifications, F09 human checkpoints | G6: status docs match code |
| **P2 Startup tier** | Second tenant class, safely — no data exchange with VC tenants inside VC-OS (product principle 6, 2026-11-23) | F04 identity + frontend, F05 improvement memo, F06 quota, F24 report export (founder sends it), **F31** founder ↔ VC exchange outside VC-OS + cross-class isolation harness | G5 incl. TC-SEC suite with startup-sandbox tenants and the F31 cross-class suite |
| **P3 Data and quality** | Competitive parity items | F10 benchmarks, F11 connectors + OCR, F12 market signals, F13 continuous risk, F25 batch screening, F26 cross-document consistency | G5 |
| **P4 Roadmap** | Differentiators | F14 investor-fit suggestions (public data only), F15 practice mode, F16 comparables seed, F23 outreach assistant | G5; SYS-D-01/02 resolved 2026-11-23 (per-tenant learning; no in-platform sharing) |
| **P5 Cloud** | AWS target | F18 | separate spec |

## 2. Dependency order (why this order)
```
SYS-T01 CI ─┬─► F01 tenancy ─┬─► F03 outcomes ─► F04–F06 startup tier ─► F14 investor-fit (public data)
            │                └─► F08 audit trail ─► F07 memo approval
            └─► F02 guardrails ─► F09 checkpoints ─► F15 practice mode
F02 guardrails ─► F19 gateway ─► F20 LangGraph ─┬─► F09 checkpoints (LangGraph interrupts)
F21 observability ───────────┘                   └─► F15 practice mode, F05 improvement memo
F17 deploy proof ─► E2E suite (tests/e2e) used by every later G5
```
- F01 before anything that adds tenant data (F03, F04–F06): adding data before RLS multiplies the retrofit.
- F02 before new AI features (F05, F15): guard chokepoint first, features on top.
- F08 before F03: outcomes are written when a final decision is recorded.

## 3. Parallel work (agent team)
Two independent streams can run at once with separate implementers: **Stream A** F01 (touches `shared/db`, `shared/auth`, migrations); **Stream B** F02 (touches `shared/llm`, prompt call sites). They overlap only at the LLM-context tenant check — F02-T08 waits for F01-T03.

## 4. Rollback principle
Every migration has a down step; RLS can be disabled per table in an emergency by a DBA with audit logging; guard pipeline has a fail-closed default and a logged, time-boxed bypass only for the platform operator `[DECISION NEEDED: allow bypass at all?]`.
