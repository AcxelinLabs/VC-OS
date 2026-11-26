# Feature Registry

**Status:** Draft v0.2 (2026-11-14). Phase = proposed, needs product-owner approval. "Spec" = state of the feature's 7-file folder (all are drafts; no gate approved).

| ID | Feature | Phase | Origin (previous requirement) | Current state (evidence) | Spec | Depends on |
|---|---|---|---|---|---|---|
| F01 | Tenant isolation (RLS, tenant-bound sessions, JWT hardening, store scoping, startup-sandbox namespace) | P0 | SYS-PR-12, PR-16 | **Partial 2026-11-15** — RLS forced on 31 tables, tenant-bound sessions, least-privilege roles + startup check, tenant-aware consumers, sandbox guard, erasure; strict local run 688 passed / 0 skipped; CI not yet run on GitHub [doc: docs/GAP_ANALYSIS.md §A11a] (was: app-layer filters only, superuser login) | Draft | SYS-T01 |
| F02 | AI guardrails (injection, PII/PHI, grounding, tenant-safe context, agent tool scope, adversarial eval) | P0 | SYS-PR-15 | No guards in code [code: grep 2026-11-14] | Draft | SYS-T01; F01-T03 |
| F19 | Model gateway + persona/permission-aware model routing (open-source and API-key models, allow/deny) | P0 | SYS-PR-18 | Fixed task-type router, hard-coded model ids [code: shared/llm/client.py:52-59] | Draft | F02-T03 |
| F21 | AI governance, observability, LLMOps and MLOps | P0 (observability) / P1 (rest) | SYS-PR-19 | OTel setup in every service; Langfuse container unused by code; no prompt registry, model registry or AI inventory [code: shared/utils/tracing.py:12-25] [code: grep 2026-11-14] | Draft | F02, F19 |
| F20 | Agent orchestration on LangGraph / LangChain (multi-agent, checkpoints, tool scope) | P1 | SYS-PR-11 | Bespoke engine, 4 workflows; no LangChain/LangGraph in code [doc: docs/GAP_ANALYSIS.md §A10] | Draft | F01, F02, F19, F21 |
| F03 | Deal-outcome tracking + per-tenant signal learning + score history | P1 | SYS-PR-13 | Not implemented [§D9] | Draft | F01, F08 |
| F07 | Memo approval workflow + non-JSON export | P1 | SYS-PR-07 | Implemented 2026-11-22 (submit → approval queue → decision via Kafka, version lock, new draft, Markdown/PDF export, UI) — was: no approve/reject endpoint [§D2] | v0.3, see tasks.md; open: DOCX (owner decision), CJK PDF font, generation needs the paid run | F08 |
| F08 | Audit trail document linkage + real notifications (email/Slack) | P1 | SYS-PR-10 | Free-text only; placeholder notifier [§D3, §D4] | Draft | F01 |
| F09 | Agent human checkpoints (pause/resume) | P1 | SYS-PR-11 | Not implemented [§D5] | Draft | F20 (if LangGraph chosen), F08 |
| F04 | Startup identity + startup frontend | P2 | SYS-PR-14 | Partial (2026-11-23): self sign-up + e-mail verification, onboarding to `startup-sandbox:<id>`, consent gate, upload limits, workspace deletion with erasure + e-mail, founder pages `/startup/*`, no-mock-auth check — tested on real Keycloak/Mailpit/Postgres/stores; open: plan tier into routing (F06), terms text approval, AV scanning decision | v0.2 (2026-11-23): all files; tasks.md per-task status | F01, F02, F19 |
| F05 | Improvement-memo mode | P2 | SYS-PR-14 | Partial (2026-11-24): founder feedback memo built end to end (own documents only, page-cited points, fixed comparables text, disclaimer, `/startup/feedback`, routing + measurement); refused today because no model meets the measured 0.80 floor (Sonnet 5.5/4.6 0.778); quota waits for F06 | v0.2 (2026-11-24): design, tasks | F02, F04, F19 |
| F06 | Free-tier quota + billing hook | P2 | SYS-PR-14 | Partial (2026-11-26): plans config, rolling 30-day review quota enforced before any model call (IAM, race-safe), Stripe TEST checkout + signed idempotent webhook, audit, Plan page; open: owner's Stripe test key + real checkout/webhook run, Pro/Launch limits, plan tier into routing | v0.2 (2026-11-26) | F04, F19 |
| F10 | Financial stage/sector benchmarks | P3 | SYS-PR-06 | Hardcoded thresholds [code: services/financial/app/core/anomaly_detector.py:15-19] | Draft | data-source decision, F21 (MLOps) |
| F11 | Email/Drive connectors + screenshot OCR | P3 | SYS-PR-01 | DB records only; no OCR [§D1] | Draft | F02 |
| F12 | Market-intel signals (GitHub, HN) | P3 | SYS-PR-05 | Tavily only [§D7] | Draft | F02 |
| F13 | Continuous risk scanning | P3 | SYS-PR-08 | One-shot [§D8] | Draft | F01, F08 |
| F14 | Investor-fit suggestions from public data (was: warm-intro matcher; re-scoped 2026-11-23 — no VC-tenant data, no intros through VC-OS) | P4 | Slide 12 | Not built | Draft v0.2 (2026-11-23) | F04, F06, F16, F21 |
| F15 | Practice-mode Q&A simulator | P4 | Slide 12 | Not built | Draft | F02, F04, F06, F19, F20 |
| F16 | Comparables data seed (platform reference data) | P4 | Slide 12 | Not built | Draft | data-licensing decision, F01 |
| F17 | Local Docker deployment verification | P0 | — | **Partial 2026-11-21** — first full-stack run: 20 containers healthy, smoke passed (sign-in, upload, ingestion → Kafka → RAG with local embeddings); 11 deviations fixed (see tasks.md) | Draft | Docker daemon |
| F18 | AWS migration | P5 | `docs/AWS_DEPLOYMENT.md` | Nothing in code [§A] | Draft | F01, F02, F19, F20, F21 |
| F22 | Agent memory (working, conversation, long-term semantic, episodic, entity, procedural) | P1 | Slide 4 #2 "institutional memory" | No agent memory store [code: grep 2026-11-15] | Draft | F01, F02, F20, F21 |
| F23 | Investor outreach assistant (drafts only) + founder outreach tracker | P4 | competitor gap; Slide 12 CRM-lite | Not built | Draft | F04, F06, F14, F16, F19, F20 |
| F24 | Report export and data-room pack for founders (re-scoped 2026-11-23: files the founder downloads and e-mails; no VC-OS-hosted share links) | P2 | competitor gap; Slide 12, 14 | Not built for founders; VC memo export Markdown/PDF implemented (F07) | Draft v0.2 (2026-11-23) | F04, F05, F07, F17-T07 |
| F25 | Batch / cohort screening + thesis fit | P3 | competitor gap | Single-startup scoring only [§E] | Draft | F01, F02, F07, F19 |
| F26 | Cross-document consistency (contradiction detection) | P3 | competitor gap | Not built | Draft | F02, F19 |
| F27 | Document-type-aware ingestion and chunking (pitch decks PPT/PDF, financials, cap tables, term sheets, agreements, resumes, investor updates…) | P1 (T01–T04 bug fixes) / P2 | user requirement 2026-11-15 | **RAG indexing via Kafka broken** — consumer selects non-existent `raw_documents.doc_type` [test: psql 2026-11-15]; type vocabularies disagree; structure not persisted | Draft | F01-T02, F02, F19 |
| F28 | Web research agent (search → safe fetch → extract → injection/PII scan → cited synthesis; research panel UI; replaces direct Tavily calls) | P2 | owner question 2026-11-15; SYS market-intel + risk | Tavily snippets only, silent `[]` without key [code: services/market-intel/app/core/web_search.py:41-46]; risk API never runs web screening [code: services/risk/app/api/risk.py:28-36]; agent `web_search` tool declared only [code: services/agent-runtime/app/core/tool_registry.py:13-20] | Draft | F01, F02, F19, F20, F21 |
| F29 | Multi-tenant administration console: platform (SaaS operator) admins/users, VC-firm admins/users, startup-tenant admins/users — user and role management, tenant settings (incl. AI policy), in-app notifications, cost management (per-tenant weekly LLM + agent-tool cost, budgets) | P1 | owner requirement 2026-11-19 | Partial — consoles, registry, users, settings, notifications, budgets built (2026-11-20) | Partial (2026-11-20): built in every layer, see tasks.md; open: retention/web-research enforcement, e-mail notifications (D4), non-local Keycloak admin secret | F01, F19 (NR-20), F04 (startup tenants), F06 (budgets), F08 (notifications) |
| F30 | Fund policy documents for startup and pitch evaluation (upload, scope: all / selected startups / stage-sector, approval-gated versions, RAG retrieval as `fund_policy`, cited policy-fit section, injection-safe) | P1 | owner requirement 2026-11-22 | Not built — only structured thesis filters exist [code: services/screening/app/core/rules_engine.py] | v0.4 (2026-11-23): decisions D1–D8 + "all applicable policies, each cited"; **T12, T13 Implemented** (RAG direct index removed, delete/retention protections); **T14 Implemented** (document versions, startup add-only DB lock, stored originals not overwritable, superseded versions excluded from retrieval); T01–T11, T15, T16 Not built | F01, F02, F07, F19, F20 (agent tool), F21 |
| F31 | Founder ↔ VC exchange outside VC-OS: VC user uploads founder materials manually, optional VC feedback e-mail (explicit send), founder enters it manually; cross-class isolation harness | P2 | owner decision 2026-11-23 (Slide 11 rewritten) | Not built — upload path exists (F30-T14); no e-mail sending (F29 D4); no cross-class suite | Draft v0.1 (2026-11-23): all 7 files | F01, F02, F04, F05, F19, F29 (e-mail), F30 |

All `§` references are to `docs/GAP_ANALYSIS.md`. **Every row is a specification, not an implementation** — "Draft" means the spec exists; code status is in the "Current state" column (rule R-EV-05).

## Competitor gaps → features
Source: `docs/VC-OS_Feature_Status_and_Competitor_Comparison.md` §4 (competitor claims are vendor-reported, unverified).

| Competitor capability (claimed) | Competitor | VC-OS coverage |
|---|---|---|
| Free readiness score, slide-by-slide fixes | Evalyze, Pitchera | F04, F05, F06 |
| Benchmark vs. funded companies at same stage | Evalyze | F10, F16 |
| Investor matching across a large investor database | Evalyze | F14 (opt-in VC-OS firms) + F16 (licensed reference data) |
| AI-drafted investor outreach, founder sends | Evalyze | **F23 (new)** |
| Shareable PDF report | Pitchera | **F24** (as a downloadable export the founder sends; no hosted links — 2026-11-23) |
| Likely investor questions with answer guidance | Pitchera | F15 |
| Re-checks / progress over versions | Pitchera | F03-NR-10, F26-NR-05 |
| Thesis-weighted batch screening and ranking | peachdeck, PitchAI, Venture Intake | **F25 (new)** |
| Contradiction detection with source references | Venture Diligence | **F26 (new)** |
| Diligence memo from deck | Growthsphere | already built (memo service) + F07 export |
| EU / self-hosted data residency | peachdeck, Venture Diligence | F19-NR-06 (`self_hosted_only`), F18 region decision |
