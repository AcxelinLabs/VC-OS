---
marp: true
theme: default
paginate: true
size: 16:9
title: VC-OS — Customer Presentation (previous version)
description: Slide deck reproduced from docs/CUSTOMER_PRESENTATION.md, with current-status speaker notes
---
<!-- ARCHIVED previous version. Superseded 2026-11-23 (owner decision): the "Platform Effect" slide (startup decks as a deal-flow channel inside VC-OS; outcomes feeding the scoring models startups use), "signalled interest" in the warm-intro matcher, and shareable deal-room links are WITHDRAWN. No data is exchanged between startup and VC workspaces inside VC-OS. Current text: docs/CUSTOMER_PRESENTATION.md Slide 11; specs/steering/product.md principle 6. -->

<!-- _class: lead -->
# VC-OS — Customer Presentation
### Previous version (source: `docs/CUSTOMER_PRESENTATION.md`, file dated 2026-04-11)

Reproduced as slides on 2026-11-15. **Slide text is unchanged from the original.** Many "✅ Implemented" claims were later found to be partial or absent — see each slide's speaker notes and `docs/GAP_ANALYSIS.md`. Do not present externally without the truth pass in `specs/system/tasks.md` SYS-T08.

<!-- Speaker note: this deck is a historical record. Current status lives in docs/VC-OS_Feature_Status_and_Competitor_Comparison.md. -->

---

# Slide 1 — VC-OS
**The AI Operating System That Rewrites How Capital Meets Ideas**

*"From inbox to investment decision in hours, not weeks. From pitch deck to term sheet, powered by AI."*

Presenter: [Your Name] · Audience: Venture Capital Firms & Founders

**The AI-Native Operating System for Venture Capital** — *One platform. Two audiences. Unfair advantage for both.*

---

# Slide 2 — The Two-Sided Market We Serve

| | Venture Capital Firms | Startups / Founders |
|---|---|---|
| **Goal** | Find and fund the next unicorn faster than competitors | Raise capital and get an honest, AI-backed second opinion on their pitch |
| **Pain** | Drowning in 1000s of decks, missing signals, slow IC process | Slow rejections, no feedback, generic advice, expensive consultants |
| **VC-OS delivers** | 10× deal throughput, automated due diligence, AI-written IC memos | Instant AI feedback, scoring, benchmarking, improvement playbook |

One platform. Two login experiences. Network effect baked in.

<!-- Status 2026-11-15: only the VC-firm login exists; the startup experience is not built (GAP_ANALYSIS §B). -->

---

# Part A — Value Proposition for Venture Capital Firms

---

# Slide 3 — The VC's Daily Pain (1/2)

**🔴 Pain #1: Deal flow drowning**
- 200–2,000 decks arrive every month through email, forms, referrals, LinkedIn, warm intros
- Analysts spend 60–70% of their time on *triage* before any real analysis starts
- Good deals slip through the cracks because no human can read every deck carefully

**🔴 Pain #2: Scattered context**
- Pitch deck in one inbox, financial model in Dropbox, founder LinkedIn in a tab, market report on Crunchbase, comp data elsewhere
- Partners re-ask questions an analyst already answered 3 weeks ago
- Institutional memory dies when an analyst leaves

**🔴 Pain #3: Slow, inconsistent IC process**
- A single IC memo takes 8–40 hours of analyst time
- Every analyst uses a slightly different template → inconsistent rigor
- Partners hate reading long memos; analysts hate writing them

<!-- The percentages and hour figures on this slide have no cited source in the repository. -->

---

# Slide 3 — The VC's Daily Pain (2/2)

**🔴 Pain #4: Portfolio blindspots**
- Once a deal closes, operational monitoring falls off a cliff
- Quarterly updates are manual, late, and noisy
- Red flags (burn spike, churn, founder departures, legal issues) discovered *after* they become problems

**🔴 Pain #5: No audit trail for decisions**
- LPs, regulators, and internal governance demand explainability
- "Why did we pass on Company X?" — nobody remembers, no system recorded it

**🔴 Pain #6: Due diligence is grunt work**
- Reference checks, market sizing, competitive landscape, financial normalization — all manual
- Weeks of analyst hours that a competitor with AI can do in minutes

---

# Slide 4 — What VC-OS Does for VCs (1/4)

**🟢 1. Universal Deal Intake — Ingestion Service**
Drag-drop or email-forward *any* format — PDF deck, PPTX, Excel model, Word doc, URL, screenshot — and VC-OS parses, classifies, and indexes it automatically.
*Benefit:* Zero triage work. *Implemented in VC-OS:* `services/ingestion/` — connector-service, parser-service, metadata-extractor, ingestion-scheduler. ✅

**🟢 2. Entity Resolution + Knowledge Graph**
Extracts founders, companies, investors, markets, products into a **VC knowledge graph**.
*Benefit:* Institutional memory. *Implemented:* `services/entity/` — NER extractor, canonicalizer, graph-builder (Neptune). ✅

**🟢 3. Custom RAG With Your Firm's IP**
Theses, past memos, portfolio data and research embedded into a **private RAG**; answers cite *your* documents.
*Implemented:* `services/rag/` — pgvector embeddings, chunker, retrieval API with tenant isolation. ✅

<!-- Status 2026-11-15:
1 Ingestion — PARTIAL: parsers real; no email/Drive clients, no screenshot OCR; one service, not four (GAP §D1) → F11.
2 Entity — IMPLEMENTED, but on Neo4j, not Neptune (GAP §D10).
3 RAG — IMPLEMENTED on Qdrant, not pgvector (GAP §D11); embedding cache not tenant-scoped (F01-NR-09). -->

---

# Slide 4 — What VC-OS Does for VCs (2/4)

**🟢 4. Automated Screening & Scorecard** — every deal scored across team, market, traction, product, defensibility, fit with transparent reasoning. *Implemented:* `services/screening/` ✅

**🟢 5. Market Intelligence On-Demand** — public web data, competitor databases, press releases, GitHub stars, HN discussions, LinkedIn signals → market landscape report. *Implemented:* `services/market-intel/` ✅

**🟢 6. Financial Normalization & Anomaly Detection** — normalizes revenue, ARR, burn, runway, gross margin, CAC, LTV and flags anomalies vs. stage benchmarks. *Implemented:* `services/financial/` ✅

**🟢 7. AI-Drafted IC Memos** — complete IC memo with every claim citing the source document. *Implemented:* `services/memo/` — section-by-section generation with citation tracking, approval workflow. ✅

<!-- Status 2026-11-15:
4 Screening — IMPLEMENTED.
5 Market intel — PARTIAL: Tavily only; no GitHub/HN/LinkedIn (GAP §D7) → F12.
6 Financial — PARTIAL: hardcoded thresholds, no stage benchmarks (anomaly_detector.py:15-19) → F10.
7 Memo — PARTIAL: generation + citations real; no approval workflow; JSON export only (GAP §D2) → F07. -->

---

# Slide 4 — What VC-OS Does for VCs (3/4)

**🟢 8. Risk & Red-Flag Scanner** — continuously scans founder backgrounds, cap table complexity, contract terms, compliance flags. *Implemented:* `services/risk/` ✅

**🟢 9. Portfolio Monitoring & Alerts** — ingests portfolio updates, computes health scores, fires alerts. *Implemented:* `services/portfolio/` ✅

**🟢 10. Approval Workflows & Audit Trail** — every decision captured with reasoning and the exact documents that informed it. *Implemented:* `services/approval/` — queue, comments, decision log, DynamoDB Streams for notifications. ✅

<!-- Status 2026-11-15:
8 Risk — PARTIAL: one-shot, no continuous scanning (GAP §D8) → F13.
9 Portfolio — IMPLEMENTED (13/13 unit tests passed live, TEST_RESULTS §2.3).
10 Approval — PARTIAL: no document linkage; notifications are a placeholder; no DynamoDB (GAP §D3, §D4) → F08. -->

---

# Slide 4 — What VC-OS Does for VCs (4/4)

**🟢 11. Agent Runtime — Your AI Analyst Team** — multi-step agents chain screening → research → financials → memo → risk, with human checkpoints. *Implemented:* `services/agent-runtime/` — Step Functions, human-in-loop checkpoints. ✅

**🟢 12. Identity & Tenant Isolation** — enterprise SSO, granular RBAC, per-firm data isolation. *Implemented:* `services/iam/` — Cognito user pool, ABAC, row-level security in Postgres. ✅

**🟢 13. Evaluation & Continuous Improvement** — every AI decision logged with the actual outcome; learns which signals predict returns. *Implemented:* `services/eval/` — outcome tracking, model performance dashboards, A/B scoring. ✅

<!-- Status 2026-11-15:
11 Agents — PARTIAL: bespoke engine, not Step Functions; no human checkpoints (GAP §A10, §D5) → F09, F20.
12 Identity — PARTIAL: Keycloak (not Cognito); RBAC/ABAC real; NO Postgres RLS; superuser DB login (GAP §A11) → F01.
13 Eval — NOT AS DESCRIBED: RAG-quality evaluator; no outcome tracking (GAP §D9) → F03. -->

---

# Slide 5 — The VC Business Outcomes (Quantified)

| Metric | Before VC-OS | With VC-OS | Impact |
|---|---|---|---|
| Decks screened per analyst / week | 30–50 | **300–500** | **10×** |
| Time to draft IC memo | 8–40 hrs | **1–2 hrs** | **10–20×** |
| Deals surfaced from the bottom of the funnel | Unknown | **+15–30%** | Hidden alpha recovered |
| Portfolio alert lead time | Reactive (quarterly) | **Proactive (daily)** | Crisis avoided |
| Analyst onboarding time | 6 months | **2 weeks** | Your firm's IP encoded |
| LP due diligence response time | Days | **Minutes** | Explainable decisions |

**Bottom line:** One VC-OS seat replaces 2–3 junior analysts *in throughput*. ROI positive inside the first month.

<!-- None of these outcome figures has a measurement in the repository; treat as unverified projections. -->

---

# Slide 6 — How VC-OS Grows Your VC Firm's Business

1. **More deals seen** → better selection → higher-quality portfolio
2. **Faster IC cycles** → win competitive deals you'd otherwise lose
3. **Proactive portfolio ops** → higher follow-on rates, fewer write-offs
4. **Firm IP compounds** → every deal enriches the knowledge graph
5. **LP-grade governance** → easier fund-raising for Fund II, Fund III
6. **Startup-facing pipeline** → the startup tier *brings qualified deal flow to you*

<!-- Item 6 depends on the unbuilt startup tier and an undecided consent model (SYS-D-02). -->

---

# Part B — Value Proposition for Startups & Founders

---

# Slide 7 — The Founder's Daily Pain

**🔴 #1 Black-hole rejections** — 100 cold emails, 95 no reply, 5 "not a fit"; zero actionable feedback.
**🔴 #2 Advisors are expensive, biased, or absent** — fractional CFOs $5k–$20k/month; deck consultants $2k–$10k per revision; accelerators take 6–7% equity; YC rejection rate 98%.
**🔴 #3 You don't know how VCs actually think** — what do they score, how do they benchmark, what triggers "pass"?
**🔴 #4 Your pitch deck is stale the moment it's done.**
**🔴 #5 Market positioning is guesswork.**
**🔴 #6 No practice reps** — one shot at each VC meeting.

<!-- Market figures on this slide have no cited source in the repository. -->

---

# Slide 8 — What VC-OS Does for Startups (1/2)

1. **Instant AI Pitch Deck Review** — VC-grade scorecard in minutes, free for the first 3 decks. *Implemented:* screening → memo improvement mode ✅ (needs startup front-end)
2. **Slide-By-Slide Improvement Playbook** — weak slides, what's missing, examples from funded companies. ✅ (needs startup-sandbox mode)
3. **Financial Sanity Check** — normalize model, flag unrealistic assumptions, benchmark vs. funded companies. ✅
4. **Market Positioning Report** — competitive landscape and sharpest positioning. ✅
5. **Risk Self-Audit** — cap table issues, contract red flags, compliance gaps. ✅

<!-- Status 2026-11-15: no startup tier exists (GAP §B). 1–2 need F04, F05, F16; 3 needs F10 benchmarks; 4–5 work only for VC tenants today. -->

---

# Slide 8 — What VC-OS Does for Startups (2/2)

6. **VC-Ready Memo Generator** — investor-ready one-page memo and data room index. ✅
7. **Practice Mode (AI Q&A Simulator)** ⚠️ *Partially implemented* — missing workflow and UI.
8. **Comparable Funded Companies** — ⚠️ needs data ingestion job.
9. **Fundability Score & Tracker** — `services/eval/` stores score history ✅; needs dashboard UI.
10. **Warm-Intro Matcher** ⚠️ *Not yet implemented* — matching model on the entity graph.

<!-- Status 2026-11-15: 6 needs startup tier; 7 → F15; 8 → F16; 9 is NOT true — eval stores no score history (GAP §D9) → F03; 10 → F14. -->

---

# Slide 9 — The Founder Business Outcomes

| Outcome | Without VC-OS | With VC-OS |
|---|---|---|
| Deck iterations before first real VC meeting | 2–3 | **8–12** |
| Time to get actionable feedback | Weeks (if ever) | **Minutes** |
| Cost for equivalent feedback | $2k–$20k | **Free tier → $49/month** |
| VC meetings caught flat-footed on a number | High | **Near zero** |
| Confidence walking into a first meeting | Anxious | **Prepared** |
| Fundability score trajectory | Unknown | **Tracked** |

*"Like having a former VC partner on speed-dial, 24/7, for the price of a Netflix subscription."*

---

# Slide 10 — How VC-OS Grows the Founder's Business

1. **Better decks** → higher first-meeting conversion rate
2. **Financial rigor** → higher term-sheet conversion rate
3. **Market positioning** → stronger negotiating leverage on valuation
4. **Risk self-audit** → faster, smoother diligence
5. **Warm-intro matching** → efficient targeting, less founder burnout
6. **Fundability tracker** → objective evidence the story is improving

---

# Part C — The Network Effect

---

# Slide 11 — The Platform Effect

> **WITHDRAWN 2026-11-23 (owner decision).** Startup and VC workspaces never exchange data inside VC-OS. Founders e-mail materials; VC users upload them manually; outcomes improve only the VC firm's own models; VC users may e-mail questions/outcomes, which founders upload manually. Current version: `docs/CUSTOMER_PRESENTATION.md` Slide 11.

VC-OS is the **only** platform where:
1. **Founders self-serve an AI review** → improve their deck → raise on VC-OS's startup tier.
2. **Those improved decks** become a qualified inbound deal-flow channel for VC firms on VC-OS.
3. **VC firms** evaluate with AI and record outcomes.
4. **Outcomes feed back** into the scoring models, making reviews more accurate for the next startup.

**VCs win:** better deal flow, pre-qualified by AI. **Startups win:** a direct path to VCs using the same analytical language.

<!-- Status 2026-11-15: "only platform" is contradicted by competitors (docs/COMPETITIVE_BRIEF_FUNDING_READINESS.md). Steps 2 and 4 cross tenant boundaries and need decisions SYS-D-02 and SYS-D-01. -->

---

# Part D — Feature Implementation Status

---

# Slide 12 — Implemented vs. To-Build (1/2)

**✅ Fully implemented (13 microservices live)** — Ingestion, Entity, RAG, Screening, Market Intel, Financial, Memo, Risk, Portfolio, Approval, Agent Runtime, IAM, Eval.

**⚠️ Partially implemented (needs startup UI/flow)**
| Gap | Missing | Effort |
|---|---|---|
| Startup frontend | Separate Next.js app at `startups.vc-os.io` | 2 weeks |
| Startup Cognito pool | Second user pool + JWT branching | 3 days |
| Startup-sandbox isolation | Runtime `startup-sandbox:<id>` + RAG exclusion | 1 week |
| Improvement-memo mode | Second prompt template | 2 days |
| Fundability dashboard | Startup UI showing trajectory | 3 days |
| Free-tier quota + Stripe | Stripe + 3-deck/month quota | 1 week |

<!-- Status 2026-11-15: the "fully implemented" list is overstated — 9 of 13 have documented gaps (comparison doc §3.2). Partial items map to F04, F01, F05, F03, F06. -->

---

# Slide 12 — Implemented vs. To-Build (2/2)

**🔴 Not yet implemented**
| Feature | Effort | Priority |
|---|---|---|
| Practice-Mode AI Q&A Simulator | 2 weeks | HIGH |
| Warm-Intro Matcher | 2 weeks | HIGH |
| Comparable Funded Companies data seed | 1–2 weeks | HIGH |
| Public-deck corpus ingestion | 1 week | MEDIUM |
| Founder background check integration | 2 weeks | MEDIUM |
| Deal-room export (shareable link) | 3 days | MEDIUM |
| Investor CRM lite for founders | 1 week | LOW |
| Slack / email integrations for VCs | 3 days | MEDIUM |
| LP reporting pack generator | 1 week | LOW |

<!-- Specs: F15, F14, F16 (data seed + corpus), F13 (background checks, public sources only), F07 (export), F08 (Slack/email). CRM-lite and LP pack are not yet specced. -->

---

# Slide 13 — 6-Week Build Plan to Close the Gaps

- **Week 1** — `startups.vc-os.io` frontend + second Cognito pool
- **Week 2** — improvement-memo template + startup-sandbox RAG isolation
- **Week 3** — fundability dashboard + Stripe paywall + free-tier quota
- **Week 4** — Practice-Mode Q&A agent workflow + chat UI
- **Week 5** — Warm-Intro Matcher + comparable company data seed
- **Week 6** — Deal-room export + Slack/email integrations + polish

At the end of 6 weeks, both customer tiers are feature-complete for GA launch.

<!-- Superseded by specs/system/plan.md, which puts tenancy (F01), guardrails (F02), model routing (F19) and observability (F21) first. -->

---

# Part E — Pricing Preview

---

# Slide 14 — Pricing Model

**VC firm tiers**
| Tier | Price | Seats | Key features |
|---|---|---|---|
| Starter | $2,000 / mo | 5 | Ingestion, screening, memo draft, basic portfolio |
| Growth | $6,000 / mo | 15 | + Risk scanner, market intel, agent workflows, integrations |
| Enterprise | Custom | Unlimited | + Silo tenancy, SSO, dedicated Aurora cluster, custom RAG training |

**Startup tiers**
| Tier | Price | Limits |
|---|---|---|
| Free | $0 | 3 deck reviews / month, fundability score, basic feedback |
| Pro | $49 / mo | Unlimited reviews, practice mode, financial sanity check, comparable companies |
| Launch | $199 one-time | Full data room + memo export + 1 warm-intro match |

Revenue blend: 80% VC firms + 20% startups.

<!-- Competitor pricing for comparison: docs/VC-OS_Feature_Status_and_Competitor_Comparison.md §4.1. Plan tiers drive F19 routing policy and F06 quota. -->

---

# Part F — Call to Action

---

# Slide 15 — Why Now

- **LLMs finally good enough** to draft real IC memos with citations (Claude Sonnet 4.6 / Opus 4.6 via Bedrock).
- **VCs facing fee-compression and LP pressure** to prove operational efficiency.
- **Startup funding market is tougher than ever** — founders will pay for any edge.
- **AWS serverless stack** makes multi-tenant SaaS profitable at <$500/month infra cost per firm.
- **No incumbent** has built this specifically as an AI-native OS.

<!-- Status 2026-11-15: no Bedrock or AWS code exists (GAP §A); cost figure is a projection; "no incumbent" is contradicted by the competitive brief. -->

---

# Slide 16 — What We're Asking For

**For VC firms**
- 30-minute demo → 2-week pilot on your current deal flow → decide.
- We'll migrate your last 50 decks and generate 5 full IC memos for free in the pilot.

**For startups**
- Sign up free at `startups.vc-os.io`, upload your deck, get your fundability score in 5 minutes.
- Share it with your co-founder. We'll do the rest.

<!-- The startup sign-up does not exist yet (F04). -->

---

# Slide 17 — Contact

**VC-OS** — The AI Operating System for Venture Capital

Email: hello@vc-os.io · Demo: calendly.com/vc-os/demo · Startups: startups.vc-os.io

*"Your next 10× deal is already in someone's inbox. VC-OS is how you find it first."*

<!-- Contact details reproduced from the source; not verified as live. -->

---

# Appendix A — Architecture Summary (for technical buyers)

- **13 microservices** on AWS serverless (Lambda + Fargate Spot + Step Functions)
- **Aurora Serverless v2 Postgres** with `pgvector` (shared cluster, per-service schemas, RLS tenant isolation)
- **Amazon Bedrock** for Claude Sonnet/Opus + Titan embeddings
- **Cognito** two user pools (VC firms + startups)
- **EventBridge + SQS** · **S3 tenant-prefixed storage** · **Neptune Serverless** · **CloudWatch + X-Ray** · **Terraform**
- **Cost:** ~$200–500/month per firm idle-to-light, ~$500–800/month active
- Full architecture: `docs/AWS_DEPLOYMENT.md`

<!-- Status 2026-11-15: this is the TARGET architecture; the as-built stack is Docker Compose + Postgres + Qdrant + Neo4j + Kafka + Keycloak + Ollama/Anthropic (specs/steering/tech.md, docs/images/vc-os-architecture.svg). -->

---

# Appendix B — Security & Compliance Story

- **SOC 2 Type II ready** (audit trail, encryption at rest & in transit, RBAC via Cognito)
- **Tenant isolation** at DB (RLS), storage (S3 IAM), and application (middleware) layers
- **VPC endpoints** for Bedrock (data never leaves the VPC)
- **Bedrock Guardrails** for prompt-injection and PII filtering
- **Encryption:** KMS customer-managed keys per enterprise tenant
- **Data residency:** region pinning for EU / APAC tenants (Silo model)
- **Deletion:** GDPR right-to-erasure via tenant-prefix S3 delete + Aurora row purge

<!-- Status 2026-11-15: NOT IMPLEMENTED — no RLS, no guardrails, no VPC endpoints, no KMS per tenant, no SOC 2 audit (GAP §A11; specs F01, F02, F21-R-05). Do not use this slide with buyers until these exist. -->
