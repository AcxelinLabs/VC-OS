# VC-OS — Feature Status and Competitor Comparison

*Implemented, partially implemented and planned features, compared with startup funding-readiness and VC-screening products.*

**Prepared:** 2026-11-14 · **VC-OS basis:** code audit of 2026-07-13 and deployment changes of 2026-07-15 · **Competitor basis:** public vendor pages and web-search summaries retrieved 2026-11-14

**Citations:** `[E#]` are external sources and are clickable links (full list in [Section 7](#7-references)). `[I#]` are internal project documents; marks such as §D6 point to a section inside that document. Code locations are quoted as repository paths.

![VC-OS architecture and feature status](images/vc-os-architecture.svg)

*Figure 1 — As-built architecture, colour-coded by implementation status, with planned and proposed additions. Source: [I3], [I5].*

---

## 1. Summary

- **VC-OS today:** 16 capability areas are implemented and tested — ingestion, entity graph, private RAG with citations, screening, market intel, financials, memo drafting, risk, portfolio monitoring, approvals, agent workflows, IAM, evaluation, LLM routing, the VC-firm frontend and a local Docker stack. About 470 test functions exist; 27 of the 28 that were run live passed. [I3] [I7]
- **Partially implemented:** 11 items are described in the customer presentation as done but are incomplete — most notably deal-outcome learning (the eval service is a RAG-quality tool), email/Drive connectors and OCR, memo approval, audit-trail document linkage, notifications, human checkpoints, stage benchmarks and database-level tenant isolation. [I3] §D
- **Planned:** 17 items. Six complete the startup tier (frontend, identity, sandbox isolation, improvement memo, fundability dashboard, quota/paywall); nine roadmap features are not built (practice mode, investor-fit suggestions — the former warm-intro matcher, re-scoped 2026-11-23 to public data only — comparables seed and others); two are proposed (deal-outcome tracking, AWS migration). [I1] Slide 12; [I2]; [I4]
- **Founder ↔ VC data (owner decision 2026-11-23):** startup and VC workspaces never exchange data inside VC-OS, and AI agents never pass data between them. Founders e-mail their materials and VC users upload them manually; VC users may e-mail questions or outcomes, and founders upload those manually. The earlier "network effect", shared outcome learning, deal-flow channel and VC "interest" signals are withdrawn. See `specs/steering/product.md` principle 6 and spec F31.
- **Competitors:** founder-side deck scoring is a crowded, largely free market (at least ten tools). Evalyze pairs a readiness score with investor matching and a claimed 8,000-raise benchmark; Pitchera sells a $49 deep report. VC-side tools score decks against a fund thesis and lead on data-residency messaging. [E1](https://www.evalyze.ai/) [E2](https://pitchera.ai/) [E3](https://peachdeck.vc/)
- **Where VC-OS is differentiated:** one system from intake to portfolio, multi-format and financial-model intake, risk self-audit and citation-grounded memos. **Where it is behind:** no founder-facing product yet, no benchmark or investor dataset, and security claims that outrun the code. See [Section 5](#5-what-the-comparison-means).

## 2. Status legend

| Marker | Meaning |
|---|---|
| 🟢 Implemented / Strong | Built in code and covered by tests (audit-confirmed, not skeleton code). |
| 🟡 Partial / Adequate | Exists, but narrower than described or with a documented gap. |
| 🟠 Weak | Exists in limited form. |
| 🔴 Absent / Planned | Not built today (VC-OS) or not offered (competitor). |
| ⚪ n.s. | Not stated on the competitor's page — unknown, not absent. |

## 3. VC-OS feature status

### 3.1 Implemented features 🟢

Verified by reading source and tests in the 2026-07-13 audit; test counts are approximate function counts. Live runs: shared LLM router (5 of 6 passed), financial anomaly detector (9 of 9), portfolio health and alerts (13 of 13).

| # | Capability | Service / location | What the code does | Tests | Source |
|---|---|---|---|---|---|
| 1 | Multi-format document ingestion | `services/ingestion` | Parsers for PDF, DOCX/DOC, XLSX/XLS, PPTX/PPT, HTML/TXT, EML/MSG and CSV; presigned upload + confirm; deduplicator; tenant-scoped queries on every endpoint. | ~49 | [I3] §E |
| 2 | Entity extraction, canonicalization and knowledge graph | `services/entity` | LLM-based NER; 3-stage canonicalization (domain match, embedding cosine ≥ 0.92, fuzzy name ≥ 0.85); Neo4j graph writer with tenant-scoped Cypher; Kafka consumer wired to ingestion. | ~26 | [I3] §E |
| 3 | Private RAG with citations | `services/rag` | Hybrid retrieval: dense (Qdrant) + BM25 + RRF fusion + LLM reranker; citation builder (document, page/slide, source ref); `tenant_id` filter on every search/upsert/delete. | ~55 | [I3] §A7, §E |
| 4 | Screening scorecard | `services/screening` | Configurable weighted rubric templates; LLM-scored dimensions with reasoning; composite score; ranked pipeline endpoint. | ~20+ | [I3] §E |
| 5 | Market intelligence | `services/market-intel` | Tavily web search plus LLM synthesis: competitor extraction, trend summaries, peer comparison. | ~17 | [I3] §D7 |
| 6 | Financial KPI extraction and anomaly detection | `services/financial` | Derived KPIs (LTV:CAC, runway, burn multiple); scenario analysis; rule-based anomaly detector (runway, burn spike, revenue cliff, CAC jump, churn spike). | ~41; anomaly detector 9/9 live | [I3] §D6, [I7] §2.2 |
| 7 | IC memo drafting with citations | `services/memo` | Section-by-section generation with parallel context from RAG, Screening, Financial and Market-intel; token-overlap citation builder; versioned section updates. | ~17 | [I3] §D2 |
| 8 | Risk and red-flag scanning | `services/risk` | Contract analyzer, compliance checker, cap-table analyzer, adverse-event detector and red-flag reporter with severity aggregation (API-triggered). | ~24 | [I3] §D8 |
| 9 | Portfolio monitoring and alerts | `services/portfolio` | Weighted health score (financial 35%, growth 30%, team 15%, market 20%); alert engine (runway, burn multiple, churn, ARR decline, exec-departure regex); watchlist; LLM report. | 18; 13/13 live | [I3] §E, [I7] §2.3 |
| 10 | Approval decisions and queue | `services/approval` | Decision and ReviewItem models, comments, override-rate analytics. | 16 | [I3] §D3 |
| 11 | Agent workflows | `services/agent-runtime` | Bespoke async engine; four cross-service workflows (`startup_intake`, `full_diligence`, `portfolio_health`, `market_scan`) over HTTP with execution tracing. | 31 unit, 0 integration | [I3] §A10, §E |
| 12 | Identity and access control | `services/iam`, `shared/auth` | Keycloak RS256 JWT validation; role-based access via `require_roles()`; ABAC permission matrix with sensitivity gate; audit log. | 50 | [I3] §A5 |
| 13 | LLM evaluation | `services/eval` | RAGAS-style retrieval precision/recall, faithfulness and hallucination scoring; cost and latency tracking. (A RAG-quality tool, not a deal-outcome tracker — see 3.2.) | 54 | [I3] §D9 |
| 14 | LLM task routing (F19 model gateway) | `shared/llm/{gateway,policy,catalog}.py`, `config/llm/*.yaml` | *Corrected 2026-11-19 — the earlier text (fixed tiers, `LLM_LOCAL_PROVIDER`, embeddings bypassing the router) no longer describes the code.* Every guarded call goes through the gateway: a routing policy (deny by default; read-only roles, startup workspaces, partner sign-off for analysts' IC memos; personal data (C3) to self-hosted models only) and a catalog with verified prices and **measured** per-task quality; the cheapest model at or above the task's quality floor is chosen; provider-error fallback and one escalation on invalid output; content-free per-tenant usage records with weekly cost report (eval `/v1/usage/weekly`, admin Usage page). Status per task in `specs/features/F19-model-gateway-routing/tasks.md` (Partial overall). | shared `test_model_gateway.py`, `test_web_search_usage.py`; eval `test_usage_db.py` (12), `test_cost_tracker.py`; UI `usage.test.tsx` (7) + `e2e/usage.spec.ts` (2). Full strict run 2026-11-20: 941 passed, 0 failed, 26 paid tests paused | F19 tasks.md |
| 15 | VC-firm web frontend | `frontend/` | Next.js app: dashboard, deal pipeline, memos, portfolio, approvals, settings; Keycloak login via keycloak-js. | None found | [I3] §B1 |
| 16 | Local Docker deployment | `docker-compose*.yml`, `frontend/Dockerfile` | Compose stack with optional profiles (workflow, observability, llm-tracing; Ollama is core), resource limits, API routing via Next.js rewrites, added Keycloak frontend client. Config files parse; the full stack has **not yet been run end to end**. | Not executed | [I5] |

### 3.2 Partially implemented — marketed as done, incomplete in code 🟡

| # | Feature | Claim in customer presentation | What exists | What is missing | Source |
|---|---|---|---|---|---|
| 1 | Universal deal intake (email / Drive / URL / screenshot) | Drag-drop or email-forward any format; parses and indexes automatically [I1] | Parsers and upload work; connectors exist only as database records. | No Gmail/IMAP/Drive client code; no screenshot or OCR parser; no dedicated URL fetcher. | [I3] §D1 |
| 2 | Memo approval workflow and export | Section-by-section generation with approval workflow [I1] | (Updated 2026-11-22, F07) Submit for approval, partner/admin decision in the approval queue, version lock after approval, new draft, reason on return; Markdown and PDF export with citations and a workspace footer; UI on the memo page. | Memo generation itself still needs the one paid run before deployment; DOCX export not offered (owner decision open); PDF has no CJK font. | [I3] §D2; specs/features/F07-memo-approval-export/tasks.md |
| 3 | LP-ready audit trail | Every decision captured with the exact documents that informed it [I1] | Decision with free-text comment and `context_json` blob. | No `document_ids` / citation linkage in the schema. | [I3] §D3 |
| 4 | Approval notifications | DynamoDB Streams for notifications [I1] | A placeholder service that only logs. | No email, Slack or message-bus dispatch; no AWS SDK use. | [I3] §D4 |
| 5 | Agent workflows with human checkpoints | Human checkpoints where you want them [I1] | Four workflows run to completion or failure. | No pending-approval state or pause/resume. | [I3] §D5 |
| 6 | Financial anomalies vs. stage benchmarks | Flags anomalies vs. stage benchmarks [I1] | Rule-based detector. | Thresholds are hardcoded constants; no stage/sector benchmark dataset. | [I3] §D6 |
| 7 | Market signals (GitHub, HN, LinkedIn) | Pulls GitHub stars, HN discussions, LinkedIn signals [I1] | Generic Tavily text search + LLM synthesis. | No GitHub/HN/LinkedIn integration; market sizing is a competitor-count heuristic. | [I3] §D7 |
| 8 | Continuous risk scanning | Continuously scans founders, cap table, contracts [I1] | One-shot, API-triggered analysis. | No scheduler or background worker; adverse-event search is generic. | [I3] §D8 |
| 9 | Outcome tracking and learning | Logs deal outcomes; learns which signals predict returns [I1] | RAG-quality evaluator (a different capability). | No deal-outcome model, signal correlation or A/B scoring. | [I3] §D9 |
| 10 | Tenant isolation | RLS in Postgres; isolation at DB, storage and app layers [I1] | Application-layer `tenant_id` filters in queries. *Corrected 2026-11-19: since 2026-11-15 (F01) Postgres row-level security is enabled and forced on every tenant table, services use least-privilege roles, Kafka consumers use tenant-bound sessions ([I3] §A11–A11a).* | *Corrected 2026-11-19:* the earlier 'no Postgres RLS anywhere' no longer holds. Remaining: not run in GitHub CI yet; full compose stack not started end to end. | [I3] §A11 |
| 11 | Stack named in docs | pgvector (RAG), Neptune (graph), Step Functions, Cognito [I1] [I2] | Qdrant, Neo4j, bespoke engine, Keycloak. | Naming mismatch only for Qdrant/Neo4j; Step Functions and Cognito are unbuilt. | [I3] §A, §D10–D11 |
| 12 | AI guardrails (prompt-injection, PII/PHI, grounding, tenant leakage) | "AI answers always cite *your* documents"; "Sectioned memo draft with citations" [I1] (CUSTOMER_PRESENTATION.md lines 85, 323) | Guard chokepoint on every model call (wrapping, injection and hidden-text detection, C4 block/quarantine, schema validation, cross-tenant canaries, content-free audit, Prometheus alerts); memo citations require two models to agree. Verified live 2026-11-19. | Live memo grounding still leaves ~2.6% of citations disputed by an independent judge (target 0); UI for quarantine, hidden-text and agent-guard review; adversarial sets for every purpose; CI not run on GitHub. | [I3] §G |

### 3.3 Planned features 🔴

Effort and priority are those stated on the presentation's Slide 12; rows 16–17 are proposals from the architecture documents, not commitments. Slide 13 sequences rows 1–15 in a six-week plan. [I1]

| # | Feature | Description | Effort | Priority | Source |
|---|---|---|---|---|---|
| 1 | Startup-facing frontend | Separate Next.js app (`startups.vc-os.io`) with reduced UI for founders. *(Updated 2026-11-23, F04 — **Partial**: built as the route group `/startup` in the same app by owner decision: sign-up, onboarding, documents with versions, team, settings, workspace deletion, legal pages; tested in browser on the real stack. Feedback, history, plan and practice pages follow F05/F03/F06/F15.)* | 2 weeks | Required for startup tier | [I1] Slide 12; spec F04 |
| 2 | Second identity boundary for startups | Startup user pool / realm with `user_type` branching. *(Updated 2026-11-23, F04 — **Implemented** as a separate client `vc-os-startup` in the same realm (owner decision): self-registration with e-mail verification, workspace-less accounts refused everywhere except onboarding, founder tokens refused on VC routes. Plan tier for routing waits for F06.)* | 3 days | Required for startup tier | [I1] Slide 12; [I4] §3.1; spec F04 |
| 3 | Startup-sandbox tenant isolation | `startup-sandbox:<id>` tenant namespace plus RAG exclusion filter for VC queries | 1 week | Required for startup tier | [I1] Slide 12 |
| 4 | Improvement-memo mode | Founder-facing template: strengths, weaknesses, slide suggestions, comparables, next steps. *(Updated 2026-11-24, F05 — **Partial**: built end to end on the founder's own documents with page-cited points and no invented comparables; refused today because no model meets the measured 0.80 quality floor — Claude Sonnet 5.5/4.6 scored 0.778.)* | 2 days | Required for startup tier | [I1] Slide 12 |
| 5 | Fundability score dashboard | Startup UI showing score trajectory (depends on outcome/score history) | 3 days | Required for startup tier | [I1] Slide 12; [I3] §B6 |
| 6 | Free-tier quota and Stripe paywall | 3 free deck reviews/month, then paid subscription. *(Updated 2026-11-26, F06 — **Partial**: 3 reviews per rolling 30 days enforced before any model call; Stripe TEST checkout and signed webhook built and tested with locally signed events; a real Stripe test run waits for the owner's test key; Pro/Launch limits to be set by the owner.)* | 1 week | Required for startup tier | [I1] Slide 12 |
| 7 | Practice-mode AI Q&A simulator | AI VC role-plays a first meeting and scores answers | 2 weeks | HIGH | [I1] Slide 12 |
| 8 | Investor-fit suggestions (was warm-intro matcher) | Suggest investors by deck, stage and sector from **public data only**. Re-scoped 2026-11-23: no VC-workspace data and no intros through VC-OS. | 2 weeks | HIGH | [I1] Slide 12; spec F14 v0.2 |
| 9 | Comparable funded companies data seed | ETL of funded-company data into the entity graph | 1–2 weeks | HIGH | [I1] Slide 12 |
| 10 | Public-deck corpus ingestion | One-time scraper + parser job for funded decks | 1 week | MEDIUM | [I1] Slide 12 |
| 11 | Founder background-check integrations | LinkedIn / public-records connectors for the risk service (legal review recommended first) | 2 weeks | MEDIUM | [I1] Slide 12; [I4] ADR-5 |
| 12 | Report export for founders (was deal-room shareable link) | Downloadable PDF/ZIP the founder e-mails themselves. VC-OS-hosted links were withdrawn on 2026-11-23. | 3 days | MEDIUM | [I1] Slide 12; spec F24 v0.2 |
| 13 | Slack / email integrations | Event-driven notifications for VCs | 3 days | MEDIUM | [I1] Slide 12 |
| 14 | Investor CRM lite for founders | Who am I pitching, when, status | 1 week | LOW | [I1] Slide 12 |
| 15 | LP reporting pack generator | Template engine on top of the portfolio service | 1 week | LOW | [I1] Slide 12 |
| 16 | Deal-outcome tracking *(proposed)* | `DealOutcome` model plus signal-correlation endpoint; unblocks outcome-calibrated scoring and the fundability trajectory | Not estimated | Proposed P0 | [I4] §3.3; [I6] |
| 17 | AWS migration, Phase 2 *(proposed)* | Terraform, Lambda/Mangum, Aurora + pgvector + RLS, Cognito (two pools), EventBridge, Neptune, Bedrock, Step Functions. Nothing exists in code today. | 7-week plan | After Phase 1 | [I2] §15; [I3] §A |

## 4. Competitor feature comparison

VC-OS columns reflect the code audit; competitor columns are what each vendor **claims** on its own pages. None of the competitor claims is independently verified.

| Capability | VC-OS today | VC-OS planned | Evalyze | Pitchera | VC-side screeners | Sources |
|---|---|---|---|---|---|---|
| Deck scoring against a rubric, with reasoning | 🟢 Strong — engine is real, but VC-side only; no founder-facing flow | 🔴 Planned — via startup tier | 🟢 Strong — six areas, 350–850 scale vs. same-stage startups | 🟢 Strong — ten areas, 0–100 | 🟢 Strong — thesis-weighted scoring, batch ranking | [I3] §E; [E1](https://www.evalyze.ai/); [E2](https://pitchera.ai/); [E3](https://peachdeck.vc/); [E11](https://pitchai.com/for/investors) |
| Slide-by-slide fix guidance / improvement memo | 🔴 Absent — no improvement mode in memo service | 🔴 Planned — 2 days | 🟢 Strong — Pitch Deck Coach (Pro) | 🟢 Strong — paid tiers ($49+) | ⚪ n.s. | [I3] §B4; [I1] Slide 12; [E1](https://www.evalyze.ai/); [E2](https://pitchera.ai/) |
| Multi-format intake (PDF, PPTX, XLSX, DOCX, email) | 🟢 Strong — nine formats; no OCR for screenshots | 🔴 Planned — OCR proposed | ⚪ n.s. | 🟠 Weak — PDF only, up to 50 MB | ⚪ n.s. | [I3] §D1; [E2](https://pitchera.ai/) |
| Financial model normalization and anomaly check | 🟡 Adequate — KPI extraction works; thresholds hardcoded | 🔴 Planned — stage benchmarks proposed | ⚪ n.s. — unit economics are one scored area | ⚪ n.s. — financials are one scored area | ⚪ n.s. | [I3] §D6; [I4] §3.2; [E1](https://www.evalyze.ai/); [E2](https://pitchera.ai/) |
| Benchmark against funded companies at the same stage | 🔴 Absent — no benchmark or comps dataset | 🔴 Planned — comps seed, 1–2 weeks | 🟢 Strong — claims training on 8,000+ funded raises | ⚪ n.s. | ⚪ n.s. | [I1] Slide 12; [E1](https://www.evalyze.ai/) |
| Investor matching / warm intros | 🔴 Absent — matcher not built | 🔴 Planned — investor-fit suggestions from public data only; VC-OS never routes intros or shares data with VC workspaces (2026-11-23) | 🟢 Strong — 20,000+ investors, AI-drafted outreach (Pro) | ⚪ n.s. | 🟡 Adequate — peachdeck investor-fit matching (claimed) | [I1] Slide 12; [E1](https://www.evalyze.ai/); [E3](https://peachdeck.vc/) |
| Risk self-audit (cap table, contracts, compliance) | 🟡 Adequate — real analyzers; one-shot; no founder UI | 🔴 Planned — startup-facing | ⚪ n.s. | ⚪ n.s. | ⚪ n.s. — Venture Diligence cites contradiction detection | [I3] §D8; [E14](https://venture-diligence.com/en/) |
| Market / competitive positioning report | 🟡 Adequate — Tavily + LLM; heuristic sizing | 🔴 Planned — more signals | ⚪ n.s. | ⚪ n.s. | ⚪ n.s. | [I3] §D7 |
| Practice / investor Q&A preparation | 🔴 Absent — simulator not built | 🔴 Planned — 2 weeks, HIGH | ⚪ n.s. | 🟡 Adequate — likely investor questions (3 free, 10 paid) with answer guidance; static, not a simulator | ⚪ n.s. | [I1] Slide 12; [E2](https://pitchera.ai/) |
| Progress tracking (fundability trajectory) | 🔴 Absent — no score-history model | 🔴 Planned — 3 days (blocked by outcome tracking) | ⚪ n.s. | 🟠 Weak — 1–2 re-checks included in paid tiers | ⚪ n.s. | [I3] §B6; [E2](https://pitchera.ai/) |
| Outcome-calibrated scoring (learns from real deal results) | 🔴 Absent — eval service is RAG-quality only | 🔴 Planned — DealOutcome proposed | 🔴 Absent — trained on historical raises, not live outcomes (as stated) | ⚪ n.s. | ⚪ n.s. | [I3] §D9; [E1](https://www.evalyze.ai/) |
| Citation-grounded memo generation | 🟢 Strong — real citation builder; Markdown/PDF/JSON export (F07, 2026-11-22; was JSON only) | 🔴 Planned — improvement-memo variant | ⚪ n.s. | ⚪ n.s. — offers a shareable PDF report, not a memo | 🟡 Adequate — Growthsphere diligence memo and Venture Diligence source references (claimed) | [I3] §D2; [E2](https://pitchera.ai/); [E13](https://growthsphere.ai/venture-capital/); [E14](https://venture-diligence.com/en/) |
| Portfolio monitoring and approval audit trail | 🟡 Adequate — health scoring real; audit trail lacks document links; notifications are a placeholder | 🔴 Planned — LP reporting pack | ⚪ n.s. | ⚪ n.s. | 🟠 Weak — Venture Intake pipeline/CRM (claimed) | [I3] §D3–D4; [E12](https://ventureintake.com/) |
| Data confidentiality / residency | 🟠 Weak — direct Anthropic API; app-layer isolation only *(corrected 2026-11-19: Postgres RLS since 2026-11-15)*; planned VPC/Guardrails/KMS unbuilt | 🔴 Planned — Bedrock, RLS, VPC endpoints | 🟡 Adequate — third-party providers may not train on personal data; de-identified data may be used, with opt-out | 🟡 Adequate — no training on customer data; free decks deleted after 60 days, paid after 180 | 🟢 Strong — peachdeck: self-hosted in France, never trained on, deleted after analysis; Venture Diligence: German hosting | [I3] §A11; [I2] §9; [E1](https://www.evalyze.ai/); [E2](https://pitchera.ai/); [E3](https://peachdeck.vc/); [E14](https://venture-diligence.com/en/) |
| Free tier / self-serve onboarding | 🔴 Absent — no startup frontend, quota or paywall | 🔴 Planned — 3 free reviews/month | 🟢 Strong — Starter free, 3 analyses/month | 🟢 Strong — free tier, no account needed | ⚪ n.s. | [I1] Slide 14; [E1](https://www.evalyze.ai/); [E2](https://pitchera.ai/) |

### 4.1 Pricing comparison

| Product | Tier | Price | Limits / contents | Source |
|---|---|---|---|---|
| VC-OS (planned) | Startup Free | $0 | 3 deck reviews/month, fundability score, basic feedback | [I1] Slide 14 |
| VC-OS (planned) | Startup Pro | $49 / month | Unlimited reviews, practice mode, financial check, comparables | [I1] Slide 14 |
| VC-OS (planned) | Startup Launch | $199 one-time | Data room + memo export (files the founder sends) + investor-fit suggestions (was "1 warm-intro match", changed 2026-11-23) | [I1] Slide 14 |
| VC-OS (planned) | VC Starter / Growth / Enterprise | $2,000 / $6,000 per month / custom | 5 / 15 / unlimited seats | [I1] Slide 14 |
| Evalyze | Starter | Free | Up to 3 analyses/month, up to 30 investor matches, basic readiness score | [E1](https://www.evalyze.ai/) |
| Evalyze | Pro | Not on page; a linked blog cites about $12.5/month billed annually (**unverified**) | Full investor matching, Pitch Deck Coach, outreach from own inbox | [E1](https://www.evalyze.ai/) |
| Evalyze | Managed Fundraising | Flat monthly fee, amount not listed; no success fee | Team-run outreach, 500+ investor pipeline | [E1](https://www.evalyze.ai/) |
| Pitchera | Free / Deep Analysis / VC-Ready Audit | $0 / $49 / $149 | Score + 3 questions / slide-level gaps + 1 re-check / 10 investor questions + 2 re-checks | [E2](https://pitchera.ai/) |
| IQ Pitch | Paid full report | $8 or $12 per deck | Free overall readiness score; paid full reports | [E7](https://iqpitch.com/) |
| DeckScore | Free score; paid advisor option | Price not stated in the summary | Free slide-by-slide score; advisor submits to 10+ matched accelerators/VCs | [E8](https://deckscore.ai/) |
| peachdeck for VCs | — | Not published on the page | Pricing is on a separate page that was not reviewed | [E3](https://peachdeck.vc/) |

VC-OS prices are planned only: there is no Stripe integration or quota enforcement in code today. [I1] Slide 14; [I3] §B5

### 4.2 Competitor profiles

| Competitor | Segment | Reported features | Reported pricing | Evidence basis | Source |
|---|---|---|---|---|---|
| Evalyze | Founder | Six-area Startup Analyzer (350–850); Pitch Deck Coach (0–100); investor matching across 20,000+ investors; outreach drafting; managed fundraising; claims training on 8,000+ funded raises; pre-seed to Series A. | Free / Pro / managed | Fetched page | [E1](https://www.evalyze.ai/) |
| Pitchera | Founder (+ VC/programme versions) | Ten-area 0–100 score, missing slides, investor questions, shareable PDF; PDF only up to 50 MB; ~15-minute turnaround; multi-pass pipeline with a fact-check pass; no training on customer data. | $0 / $49 / $149 | Fetched page | [E2](https://pitchera.ai/) |
| peachdeck (founder) | Founder | Scores a deck against 77 criteria (102 including investor fit). | Not stated | Search summary | [E4](https://peachdeck.ai/) |
| peachdeck for VCs | VC | Thesis scoring with custom weights; batch analysis and ranking; investor-fit matching; explained assessments; processed in France on self-hosted infrastructure; not used for training. | Not listed | Fetched page | [E3](https://peachdeck.vc/) |
| SaaStr.ai | Founder | Free analyzer; traction and deck-quality grades; investment grade; benchmark-based funding-odds view. | Free | Search summary | [E5](https://saastr.ai/pitch-deck-analyzer) |
| Nautis | Founder | AI readiness score (0–100) and slide-by-slide feedback; 50 MB file limit. | Not stated | Search summary | [E6](https://getnautis.com/features/fundraising/pitch-deck-analyzer) |
| IQ Pitch | Founder | Free overall readiness score; paid full reports. | $8 or $12 per deck | Search summary | [E7](https://iqpitch.com/) |
| DeckScore | Founder | Free slide-by-slide score; paid option where an advisor submits the deck to 10+ matched accelerators and VCs. | Free / paid | Search summary | [E8](https://deckscore.ai/) |
| GetReady.vc | Founder | Five-dimension score including investor readiness; report in 24 hours. | Not stated | Search summary | [E9](https://www.getfreshventures.com/solutions/getready) |
| FundingPath.ai | Founder | Live Funding Readiness Score inside a structured funding path. | Not stated | Search summary | [E10](https://app.fundingpath.ai/) |
| PitchAI | VC | High-volume screening; claims 200+ decks/month and auto-scoring across 10+ criteria. | Not stated | Search summary | [E11](https://pitchai.com/for/investors) |
| Venture Intake | VC | VC CRM that ranks inbound pitches against fund thesis and handles deal-flow intake. | Not stated | Search summary; page failed to load | [E12](https://ventureintake.com/) |
| Growthsphere | VC | Turns a deck or website into a diligence memo; weighted scoring to rank a pipeline. | Not stated | Search summary; redirected, not followed | [E13](https://growthsphere.ai/venture-capital/) |
| Venture Diligence | VC | Structured deck analysis with source references and contradiction detection; German hosting; beta memo generation is processed via the OpenAI API. | Not stated | Search summary | [E14](https://venture-diligence.com/en/) |
| DiligenceGPT | VC (sourcing) | Identifies and organizes companies by sector, stage, geography and fund criteria, then moves shortlisted companies into deck screening. | Not stated | Search summary | [E15](https://dgpt.io/tools/deal-sourcing) |

## 5. What the comparison means

- **Treat deck scoring as parity, not the product.** Many tools offer it free; VC-OS's planned Free tier (3 reviews a month) matches Evalyze Starter. Use it as an acquisition funnel. [E1](https://www.evalyze.ai/) [I1] Slide 14
- **Revisit the $49 Pro price.** Evalyze Pro is cited near $12.5 a month and Pitchera's deep report is $49 one-time. Pro needs extras competitors do not show: financial-model check, risk self-audit and practice mode. [E1](https://www.evalyze.ai/) [E2](https://pitchera.ai/)
- **The strongest differentiator is not built.** No competitor claims to calibrate scoring on live investment outcomes, but VC-OS has no deal-outcome model yet. Building it is the highest-leverage item. [I3] §D9; [I4] §3.3
- **Close the data gap.** Evalyze claims 8,000+ funded raises and 20,000+ investors; VC-OS has neither a stage-benchmark table nor a comparables seed. [E1](https://www.evalyze.ai/) [I3] §D6
- **Align messaging with the code.** Slide 11's "only platform" and Slide 15's "no incumbent" claims do not hold against founder-side tools. Do not use VPC, Guardrails, per-tenant KMS or RLS claims with VC buyers until they exist; privacy-first VC vendors compete on exactly that. [I1] Slides 11, 15, Appendix B; [E3](https://peachdeck.vc/) [E14](https://venture-diligence.com/en/)

## 6. Caveats

- Competitor information comes from vendor pages and search-result summaries; headline numbers (benchmarks, investor counts, alignment rates) are vendor-reported and unverified. No independent review sites or customer feedback were consulted.
- Not researched: Visible.vc, Foundersuite, Slidebean, Gust, Harmonic, Affinity. Venture Intake's page failed to load and Growthsphere redirected to another domain; both rely on search summaries.
- Evalyze's Pro price comes from a blog post linked on its page, not its pricing page. Prices were taken as shown on 2026-11-14.
- VC-OS status reflects the 2026-07-13 audit. Local Docker deployment changes (2026-07-15) were validated by parsing configuration only; the full stack has not been run.
- "n.s." means the vendor page does not mention a capability, not that the capability is absent.

## 7. References

### 7.1 External sources (retrieved 2026-11-14)

- **[E1]** Evalyze — homepage (fetched) — <https://www.evalyze.ai/>
- **[E2]** Pitchera — homepage (fetched) — <https://pitchera.ai/>
- **[E3]** peachdeck for VCs (fetched) — <https://peachdeck.vc/>
- **[E4]** peachdeck — founder product (search summary) — <https://peachdeck.ai/>
- **[E5]** SaaStr.ai Pitch Deck Analyzer (search summary) — <https://saastr.ai/pitch-deck-analyzer>
- **[E6]** Nautis Pitch Deck Analyzer (search summary) — <https://getnautis.com/features/fundraising/pitch-deck-analyzer>
- **[E7]** IQ Pitch by HelpMarket (search summary) — <https://iqpitch.com/>
- **[E8]** DeckScore (search summary) — <https://deckscore.ai/>
- **[E9]** GetReady.vc — Fresh Ventures (search summary) — <https://www.getfreshventures.com/solutions/getready>
- **[E10]** FundingPath.ai (search summary) — <https://app.fundingpath.ai/>
- **[E11]** PitchAI — for investors (search summary) — <https://pitchai.com/for/investors>
- **[E12]** Venture Intake (search summary; page returned HTTP 500 when fetched) — <https://ventureintake.com/>
- **[E13]** Growthsphere — venture capital (search summary; page redirected to another domain, not followed) — <https://growthsphere.ai/venture-capital/>
- **[E14]** Venture Diligence (search summary) — <https://venture-diligence.com/en/>
- **[E15]** DiligenceGPT — deal sourcing (search summary) — <https://dgpt.io/tools/deal-sourcing>

### 7.2 Internal sources (repository documents)

- **[I1]** `docs/CUSTOMER_PRESENTATION.md` — customer presentation text: feature claims, Slide 12 status scorecard, Slide 13 build plan, Slide 14 pricing
- **[I2]** `docs/AWS_DEPLOYMENT.md` — AWS target-state architecture and 7-week migration plan
- **[I3]** `docs/GAP_ANALYSIS.md` — documentation-vs-code gap analysis (2026-07-13 audit of all 13 services, `shared/`, `frontend/`, `infrastructure/`, `tests/`)
- **[I4]** `docs/SOLUTION_ARCHITECTURE.md` — as-built architecture, Phase 1 gap-closure design, Phase 2 AWS sequencing
- **[I5]** `docs/deployment/ARCHITECTURE_CHANGES.md` — local Docker deployment fixes and architecture changes (2026-07-15)
- **[I6]** `docs/COMPETITIVE_BRIEF_FUNDING_READINESS.md` — competitive brief (2026-11-14)
- **[I7]** `docs/testing/TEST_RESULTS.md` — live test executions: shared LLM router 5/6, financial anomaly detector 9/9, portfolio 13/13
