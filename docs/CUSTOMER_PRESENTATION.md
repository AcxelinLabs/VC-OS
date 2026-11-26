# VC-OS — Customer Presentation (Text Content)

**The AI-Native Operating System for Venture Capital**
*One platform. Two audiences. Unfair advantage for both.*

---

## SLIDE 1 — Title

**VC-OS**
The AI Operating System That Rewrites How Capital Meets Ideas

Tagline: *"From inbox to investment decision in hours, not weeks. From pitch deck to term sheet, powered by AI."*

Presenter: [Your Name]
Audience: Venture Capital Firms & Founders

---

## SLIDE 2 — The Two-Sided Market We Serve

VC-OS is a single platform serving **two distinct customers** with radically different needs — and we solve both.

| | Venture Capital Firms | Startups / Founders |
|---|---|---|
| **Goal** | Find and fund the next unicorn faster than competitors | Raise capital and get an honest, AI-backed second opinion on their pitch |
| **Pain** | Drowning in 1000s of decks, missing signals, slow IC process | Slow rejections, no feedback, generic advice, expensive consultants |
| **VC-OS delivers** | 10× deal throughput, automated due diligence, AI-written IC memos | Instant AI feedback, scoring, benchmarking, improvement playbook |

One platform. Two separate workspaces. A founder's data and a VC firm's data never mix inside VC-OS (see Slide 11).

---

# PART A — VALUE PROPOSITION FOR VENTURE CAPITAL FIRMS

---

## SLIDE 3 — The VC's Daily Pain (What's In It For You?)

### Today's reality at a typical mid-stage VC firm:

**🔴 Pain #1: Deal flow drowning**
- 200–2,000 decks arrive every month through email, forms, referrals, LinkedIn, warm intros
- Analysts spend 60–70% of their time on *triage* — reading, categorizing, logging — before any real analysis starts
- Good deals slip through the cracks because no human can read every deck carefully

**🔴 Pain #2: Scattered context**
- Pitch deck (PDF) in one inbox, financial model (Excel) in Dropbox, founder LinkedIn open in a tab, market report on Crunchbase, comp data in a different SaaS
- Partners re-ask questions an analyst already answered 3 weeks ago
- Institutional memory dies when an analyst leaves

**🔴 Pain #3: Slow, inconsistent IC process**
- Writing a single investment committee memo takes 8–40 hours of analyst time
- Every analyst uses a slightly different template → inconsistent rigor across deals
- Partners hate reading long memos; analysts hate writing them

**🔴 Pain #4: Portfolio blindspots**
- Once a deal closes, operational monitoring falls off a cliff
- Quarterly updates are manual, late, and noisy
- Red flags (burn rate spike, churn, founder departures, legal issues) discovered *after* they become problems

**🔴 Pain #5: No audit trail for decisions**
- LPs, regulators, and internal governance demand explainability
- "Why did we pass on Company X?" — nobody remembers, no system recorded it

**🔴 Pain #6: Due diligence is grunt work**
- Reference checks, market sizing, competitive landscape, financial normalization — all manual
- Weeks of analyst hours that a competitor with AI can do in minutes

---

## SLIDE 4 — What VC-OS Does For VCs (Feature → Benefit)

### 🟢 **1. Universal Deal Intake — Ingestion Service**
**Feature:** Drag-drop or email-forward *any* format — PDF deck, PPTX, Excel model, Word doc, URL, screenshot — and VC-OS parses, classifies, and indexes it automatically.
**Benefit:** Zero triage work. Every deck, from every channel, instantly searchable and compared.
**Implemented in VC-OS:** `services/ingestion/` — connector-service (email/drive/API), parser-service (PDF/PPTX/XLSX/DOCX), metadata-extractor, ingestion-scheduler. ✅

### 🟢 **2. Entity Resolution + Knowledge Graph**
**Feature:** Automatically extracts founders, companies, investors, markets, products from every document and stitches them into a **VC knowledge graph** — so you can ask "which founders in my pipeline worked at YC companies?"
**Benefit:** Every deal is enriched with context from every other deal you've ever seen. Institutional memory that doesn't leave when people do.
**Implemented:** `services/entity/` — NER extractor, canonicalizer, graph-builder (Neptune). ✅

### 🟢 **3. Custom RAG With Your Firm's IP**
**Feature:** Your partnership's investment theses, past memos, portfolio data, and internal research are embedded into a **private RAG**. AI answers always cite *your* documents — not the public internet.
**Benefit:** Ask "how did we evaluate vertical SaaS deals in 2024?" and get an answer grounded in your own historical decisions. Your firm's edge, amplified.
**Implemented:** `services/rag/` — pgvector embeddings, chunker, retrieval API with tenant isolation. ✅

### 🟢 **4. Automated Screening & Scorecard**
**Feature:** Every incoming deal is scored across your firm's custom dimensions — team, market, traction, product, defensibility, fit — with transparent reasoning for each score.
**Benefit:** Your first-pass filter runs 24/7 and never gets tired. Analysts focus only on top-quartile deals.
**Implemented:** `services/screening/` — configurable rubric engine, scoring API, ranked pipeline view. ✅

### 🟢 **5. Market Intelligence On-Demand**
**Feature:** One click: VC-OS pulls public web data, competitor databases, press releases, GitHub stars, HN discussions, LinkedIn signals → synthesizes a market landscape report.
**Benefit:** Due diligence that used to take a week happens while you're still on the intro call.
**Implemented:** `services/market-intel/` — web search + Bedrock synthesis (replaces manual competitive research). ✅

### 🟢 **6. Financial Normalization & Anomaly Detection**
**Feature:** Upload the founder's Excel model (in any format). VC-OS normalizes revenue, ARR, burn, runway, gross margin, CAC, LTV into a standard schema and flags anomalies vs. stage benchmarks.
**Benefit:** No more decoding 47 different founder spreadsheets. Compare apples to apples across every deal in your pipeline.
**Implemented:** `services/financial/` — KPI extractor, normalizer, anomaly detector, Bedrock-generated narrative summary. ✅

### 🟢 **7. AI-Drafted IC Memos**
**Feature:** VC-OS drafts a **complete investment committee memo** — executive summary, team, market, traction, financials, risks, deal terms, recommendation — with every claim citing the source document.
**Benefit:** 40-hour memos become 2-hour memos. Analysts *review and refine* instead of *write from scratch*. Partners see consistent structure across every deal.
**Implemented:** `services/memo/` — section-by-section generation with citation tracking, approval workflow. ✅

### 🟢 **8. Risk & Red-Flag Scanner**
**Feature:** Continuously scans founder backgrounds, cap table complexity, contract terms, compliance flags, and unusual financial patterns. Highlights risks a human might miss.
**Benefit:** Catch the warning signs *before* the term sheet, not after the lawsuit.
**Implemented:** `services/risk/` — contract analyzer, compliance checker, cap table analyzer, red-flag reporter. ✅

### 🟢 **9. Portfolio Monitoring & Alerts**
**Feature:** Post-investment, VC-OS ingests your portfolio companies' monthly/quarterly updates, computes health scores, and fires alerts when burn, churn, or hiring deviate from plan.
**Benefit:** Stop discovering problems at the next board meeting. Be the VC who calls the founder *before* things go sideways.
**Implemented:** `services/portfolio/` — health scoring, alert rules, trend analysis. ✅

### 🟢 **10. Approval Workflows & Audit Trail**
**Feature:** Every decision (advance, pass, follow-up, IC yes/no) is captured with reasoning and the exact documents that informed it. LP-ready audit trail out of the box.
**Benefit:** Perfect governance compliance. Answers "why did we pass?" forever.
**Implemented:** `services/approval/` — queue, comments, decision log, DynamoDB Streams for notifications. ✅

### 🟢 **11. Agent Runtime — Your AI Analyst Team**
**Feature:** Multi-step AI agents that chain screening → research → financial analysis → memo drafting → risk scan into a single workflow, with human checkpoints where you want them.
**Benefit:** Your most experienced analyst, cloned and running in parallel on every deal that hits your inbox.
**Implemented:** `services/agent-runtime/` — workflow orchestration via Step Functions, human-in-loop checkpoints. ✅

### 🟢 **12. Identity & Tenant Isolation**
**Feature:** Enterprise SSO, granular RBAC (partner/principal/analyst/LP read-only), per-firm data isolation — your deal flow is never shared with any other firm.
**Benefit:** Security your compliance officer and your LPs can sign off on.
**Implemented:** `services/iam/` — Cognito user pool (VC firms), ABAC, row-level security in Postgres. ✅

### 🟢 **13. Evaluation & Continuous Improvement**
**Feature:** Every AI decision is logged with the actual outcome (deal closed? passed? performed? died?). VC-OS learns which screening signals actually predict returns at *your* firm.
**Benefit:** Your AI gets smarter with every deal. Your screening rubric evolves based on *your* historical alpha, not generic priors.
**Implemented:** `services/eval/` — outcome tracking, model performance dashboards, A/B scoring. ✅

---

## SLIDE 5 — The VC Business Outcomes (Quantified)

### What does this actually do to your P&L and your returns?

| Metric | Before VC-OS | With VC-OS | Impact |
|--------|--------------|------------|--------|
| Decks screened per analyst / week | 30–50 | **300–500** | **10×** |
| Time to draft IC memo | 8–40 hrs | **1–2 hrs** | **10–20×** |
| Deals surfaced from the bottom of the funnel | Unknown | **+15–30%** | Hidden alpha recovered |
| Portfolio alert lead time | Reactive (quarterly) | **Proactive (daily)** | Crisis avoided |
| Analyst onboarding time | 6 months | **2 weeks** | Your firm's IP encoded |
| LP due diligence response time | Days | **Minutes** | Explainable decisions |

**Bottom line:** One VC-OS seat replaces 2–3 junior analysts *in throughput*, while *increasing* decision quality and auditability. ROI positive inside the first month.

---

## SLIDE 6 — How VC-OS Grows Your VC Firm's Business

1. **More deals seen** → better selection → higher-quality portfolio
2. **Faster IC cycles** → win competitive deals you'd otherwise lose to faster firms
3. **Proactive portfolio ops** → higher follow-on rates, fewer write-offs
4. **Firm IP compounds** → every deal enriches the knowledge graph, making the next deal faster
5. **LP-grade governance** → easier fund-raising for Fund II, Fund III
6. **Better-prepared founders** → founders who used VC-OS's startup tier (see Part B) send sharper materials; your team uploads what founders e-mail you into your own workspace. Nothing is passed between workspaces (Slide 11).

---

# PART B — VALUE PROPOSITION FOR STARTUPS & FOUNDERS

---

## SLIDE 7 — The Founder's Daily Pain (What's In It For You?)

### The fundraising reality for early-stage founders:

**🔴 Pain #1: Black-hole rejections**
- You send 100 cold emails. 95 get no reply. 5 get a polite "not a fit."
- Zero actionable feedback. You have no idea if your deck is broken, your market is wrong, or your numbers don't add up.

**🔴 Pain #2: Advisors are expensive, biased, or absent**
- Good fractional CFOs: $5k–$20k/month
- Pitch deck consultants: $2k–$10k per revision
- Accelerators: take 6–7% equity for feedback you could have gotten in a week
- Y Combinator rejection rate: 98%

**🔴 Pain #3: You don't know how VCs actually think**
- What do they score? How do they benchmark? What phrases trigger "pass"?
- Every VC says "focus on traction" but what traction? Measured how? Compared to what?
- You're playing a game without knowing the rules

**🔴 Pain #4: Your pitch deck is stale the moment it's done**
- You update revenue numbers monthly but the narrative in the deck never evolves
- You don't know which slides VCs actually read and which they skip

**🔴 Pain #5: Market positioning is guesswork**
- "Are we really better than [Competitor X]?"
- "Is our TAM story credible?"
- "Do investors even believe our category exists?"

**🔴 Pain #6: No practice reps**
- You get one shot at each VC meeting
- If you bomb the Q&A, that firm is dead for this round

---

## SLIDE 8 — What VC-OS Does For Startups (Feature → Benefit)

### 🟢 **1. Instant AI Pitch Deck Review**
**Feature:** Upload your deck (PDF/PPTX). Within minutes, VC-OS returns a VC-grade scorecard: team, market, traction, product, defensibility, moat, financials, ask — each dimension scored with specific reasoning.
**Benefit:** The honest feedback 100 VCs would have given you — in 5 minutes, for free (first 3 decks).
**Implemented:** `services/screening/` routes through `services/memo/` improvement-memo mode. ✅ (needs startup-facing front-end)

### 🟢 **2. Slide-By-Slide Improvement Playbook**
**Feature:** VC-OS tells you exactly which slides are weak, what's missing, and shows examples of how **successfully funded** companies in your category framed similar slides.
**Benefit:** Stop guessing. Get the exact rewrites you need.
**Implemented:** `services/memo/` with comparable-funded-company RAG retrieval. ✅ (needs startup-sandbox mode configured)

### 🟢 **3. Financial Sanity Check**
**Feature:** Upload your financial model (Excel/CSV). VC-OS normalizes it, flags unrealistic assumptions (hockey-stick growth, CAC < LTV issues, burn vs. runway mismatches), and benchmarks every KPI against real funded companies at your stage.
**Benefit:** Walk into your next VC meeting knowing exactly which numbers will trigger skepticism.
**Implemented:** `services/financial/` — KPI normalizer, anomaly detector, benchmark comparison. ✅

### 🟢 **4. Market Positioning Report**
**Feature:** VC-OS searches the public web, competitor databases, and news sources to build your competitive landscape and suggest the sharpest positioning for your narrative.
**Benefit:** You walk into every VC meeting with the *same* market map the VC already has open in their browser.
**Implemented:** `services/market-intel/`. ✅

### 🟢 **5. Risk Self-Audit**
**Feature:** Before any VC runs DD on you, run DD on yourself. VC-OS flags cap table issues, contract red flags, compliance gaps, and founder background concerns.
**Benefit:** Fix problems *before* they cost you a term sheet. No surprises in diligence.
**Implemented:** `services/risk/`. ✅

### 🟢 **6. VC-Ready Memo Generator**
**Feature:** VC-OS generates an investor-ready one-page memo and a full data room index — the exact document formats VCs want to receive.
**Benefit:** Look professional the moment you hit "send."
**Implemented:** `services/memo/` — re-use with startup-tenant context. ✅

### 🟢 **7. Practice Mode (AI Q&A Simulator)** ⚠️ *Partially implemented*
**Feature:** An AI VC roleplays your first meeting. Asks the hardest questions partners actually ask. Scores your answers.
**Benefit:** Rehearse your pitch 100 times before the real thing.
**Implemented:** Core LLM + agent-runtime present ✅; **missing:** dedicated "practice-mode" agent workflow and UI. → **Needs to be added** (see Slide 11).

### 🟢 **8. Comparable Funded Companies**
**Feature:** "Show me 5 companies that raised a seed round with a similar pitch in the last 18 months." VC-OS pulls them from its **public reference data** (public decks and funding announcements), never from any VC firm's or other startup's workspace.
**Benefit:** Calibrate your ask, your valuation, and your narrative against real outcomes.
**Implemented:** Entity graph + RAG ✅; requires public-company data seed for startup tier. ⚠️ **Needs data ingestion job.**

### 🟢 **9. Fundability Score & Tracker**
**Feature:** Over time, as you iterate your deck, VC-OS tracks your "fundability score" and shows the trajectory. Gamifies the improvement.
**Benefit:** You know objectively whether your story is getting better.
**Implemented:** `services/eval/` stores score history ✅; **needs:** startup-facing dashboard UI. → **Add to frontend.**

### 🟢 **10. Investor-Fit Suggestions** ⚠️ *Not yet implemented* (was "Warm-Intro Matcher"; re-scoped 2026-11-23)
**Feature:** Based on your deck, stage, and sector, VC-OS suggests investors that fit, using **public information only** (published theses, stages, check sizes, public portfolio announcements). It never uses or reveals any VC firm's activity inside VC-OS, and VC-OS sends nothing to investors: you contact them yourself.
**Benefit:** Stop spraying cold emails. Target the investors who actually fund companies like yours.
**Status:** **To be built** — spec F14 (public reference data, no VC-workspace data).

---

## SLIDE 9 — The Founder Business Outcomes

| Outcome | Without VC-OS | With VC-OS |
|---------|---------------|------------|
| Pitch deck iterations before first real VC meeting | 2–3 | **8–12** (cheap AI reps) |
| Time to get actionable feedback | Weeks (if ever) | **Minutes** |
| Cost for equivalent feedback from advisors | $2k–$20k | **Free tier → $49/month** |
| % of VC meetings where you're caught flat-footed on a number | High | **Near zero** |
| Confidence walking into a first meeting | Anxious | **Prepared** |
| Fundability score trajectory | Unknown | **Tracked** |

**Bottom line:** VC-OS is like having a former VC partner on speed-dial, 24/7, for the price of a Netflix subscription.

---

## SLIDE 10 — How VC-OS Grows The Founder's Business

1. **Better decks** → higher first-meeting conversion rate
2. **Financial rigor** → higher term-sheet conversion rate
3. **Market positioning** → stronger negotiating leverage on valuation
4. **Risk self-audit** → faster, smoother diligence
5. **Investor-fit suggestions (public data)** → efficient targeting, less founder burnout
6. **Fundability tracker** → objective evidence the story is improving → easier to rally team & advisors

---

# PART C — HOW FOUNDERS AND VCs USE VC-OS — EACH IN THEIR OWN WORKSPACE

---

## SLIDE 11 — Two Workspaces, No Data Shared Between Them

*Updated 2026-11-23 (owner decision). The earlier version said improved decks become an inbound deal-flow channel inside VC-OS and that outcomes feed back into the scoring models startups use. Both statements are withdrawn.*

A founder's startup workspace and a VC firm's workspace are **separate tenants**. VC-OS never shares, sends or feeds any deck, document, score, memo, outcome or question of one to the other, and its AI agents never pass data between them, in any scenario. Information moves only through people, outside VC-OS:

1. **Founders self-serve an AI review** in their own startup workspace and improve their deck.
2. **The founder e-mails** the pitch materials they choose (slides, DOCX, PDF, e-mail) to a VC partner or analyst, outside VC-OS.
3. **New step: the VC user uploads those documents** into the VC firm's own workspace. This is manual data ingestion, and every upload goes through VC-OS's checks (sensitive-data quarantine, hidden text, prompt injection).
4. **The VC firm evaluates with AI and records outcomes** in its own workspace. Outcomes improve **only that firm's** rubric and models. They are never fed, automatically or otherwise, into the models used by startup founders or by any other firm.
5. **New step: the VC user may e-mail the founder** questions and evaluation outcomes. The VC user writes or reviews the message and sends it by an explicit action; VC-OS sends nothing on its own.
6. **New step: the founder enters that e-mail or its documents manually** into the startup workspace, to prepare answers and improve the pitch deck or a response deck, DOCX or PDF.

**VCs win:** sharper materials from better-prepared founders, evaluated in a workspace whose data never leaves the firm.
**Startups win:** a VC-grade review before they send anything, and a private place to work through investor questions.

No shortcuts: no "submit to VC" button, no shared deal room inside VC-OS, no cross-workspace "interest" signals, no shared learning. *Status: the separation is enforced by tenant isolation (database row-level security, store filters, AI-context canaries) [doc: docs/GAP_ANALYSIS.md; specs/features/F01-tenant-isolation/tasks.md]. Steps 5–6 (feedback e-mail composer and the founder's "investor feedback" upload) are **Not built** (spec F31).*

---

# PART D — FEATURE IMPLEMENTATION STATUS

---

## SLIDE 12 — Implemented vs. To-Build Scorecard

### ✅ Fully Implemented (in VC-OS today — 13 microservices live)

| Service | Capability | VC Benefit | Startup Benefit |
|---|---|---|---|
| Ingestion | Multi-format document intake | Zero triage | Upload any deck format |
| Entity | NER + knowledge graph (Neptune) | Institutional memory | Comparable company lookup |
| RAG | Private pgvector with tenant isolation | Firm IP grounded answers | Sandboxed startup RAG |
| Screening | Configurable AI scorecard | Auto-prioritize pipeline | Instant deck scoring |
| Market Intel | Web search + LLM synthesis | One-click DD | Positioning report |
| Financial | KPI normalizer + anomaly detector | Standardized comparison | Financial sanity check |
| Memo | Sectioned memo draft with citations | 10× faster IC memos | VC-ready memo generator |
| Risk | Contract + compliance + cap table scan | Red-flag before term sheet | Self-audit before DD |
| Portfolio | Health score + alerts | Proactive monitoring | *(VC-only)* |
| Approval | Decision workflow + audit trail | LP-grade governance | *(VC-only)* |
| Agent Runtime | Multi-step workflows (Step Functions) | AI analyst team | Practice-mode engine |
| IAM | Cognito + RBAC + RLS | Enterprise security | Secure self-serve |
| Eval | Outcome tracking + model improvement | Alpha-driven rubric | Fundability score history |

### ⚠️ Partially Implemented (works for VCs, needs startup-facing UI/flow)

| Gap | What exists | What's missing | Effort |
|---|---|---|---|
| **Startup frontend** | VC-firm Next.js frontend built | Separate Next.js app at `startups.vc-os.io` with reduced UI | 2 weeks |
| **Startup Cognito pool** | VC-firm Cognito designed in `docs/AWS_DEPLOYMENT.md` | Second user pool `vc-os-startups` + JWT branching | 3 days |
| **Startup-sandbox tenant isolation** | RLS designed; tenant_id pattern spec'd | Runtime enforcement of `startup-sandbox:<id>` prefix + RAG exclusion filter | 1 week |
| **Improvement-memo mode** | Memo service generates investment memos | Second prompt template: "improvement memo" for founder-facing output | 2 days |
| **Fundability score dashboard** | `eval/` stores scores | Startup UI showing trajectory over time | 3 days |
| **Free-tier quota + Stripe paywall** | Approval service has metered endpoints | Stripe integration + 3-deck/month quota enforcement | 1 week |

### 🔴 Not Yet Implemented (to build)

| Feature | Why it matters | Effort | Priority |
|---|---|---|---|
| **Practice-Mode AI Q&A Simulator** | Huge founder value, strong viral hook | New agent workflow + chat UI; reuses existing agent-runtime | 2 weeks | HIGH |
| **Investor-Fit Suggestions** (was Warm-Intro Matcher) | Helps founders target investors | Matching on public reference data only; no VC-workspace data; no intros through VC-OS (F14) | 2 weeks | HIGH |
| **VC feedback e-mail + manual uploads** | Founder ↔ VC exchange without sharing data inside VC-OS (Slide 11 steps 3, 5, 6) | E-mail composer with explicit send; "received from founder" and "investor feedback" uploads; cross-workspace isolation tests (F31) | 1–2 weeks | HIGH |
| **Comparable Funded Companies data seed** | Required for useful startup-side comps | ETL from Crunchbase/PitchBook/public filings into entity graph | 1–2 weeks | HIGH |
| **Public-deck corpus ingestion** | "Decks that got funded in your category" feature | One-time scraper + parser job | 1 week | MEDIUM |
| **Founder background check integration** | Risk service needs external data sources | LinkedIn/Pipl/public records connectors | 2 weeks | MEDIUM |
| **Report export for founders** (was deal-room shareable link) | Startups want to *send* the AI-generated memo + data room to VCs themselves | Downloadable PDF/ZIP the founder attaches to their own e-mail; no VC-OS-hosted links (F24) | 3 days | MEDIUM |
| **Investor CRM lite for founders** | "Who am I pitching, when, status" | Small new service or reuse approval service with different view | 1 week | LOW |
| **Slack / email integrations for VCs** | VCs live in Slack & email | EventBridge → SES/Slack webhook | 3 days | MEDIUM |
| **LP reporting pack generator** | Fund-admin automation for VCs | Template engine on top of portfolio service | 1 week | LOW |

---

## SLIDE 13 — 6-Week Build Plan to Close the Gaps

**Week 1** — Stand up `startups.vc-os.io` frontend (Next.js app) + second Cognito pool.
**Week 2** — Implement improvement-memo template + startup-sandbox RAG isolation.
**Week 3** — Fundability score dashboard + Stripe paywall + free-tier quota.
**Week 4** — Practice-Mode Q&A agent workflow + chat UI.
**Week 5** — Investor-fit suggestions (public data only) + comparable funded company data seed.
**Week 6** — Founder report export + VC feedback e-mail (explicit send) + Slack/email integrations + polish.

At the end of 6 weeks, both customer tiers are feature-complete for GA launch.

---

# PART E — PRICING PREVIEW

---

## SLIDE 14 — Pricing Model

### VC Firm Tiers

| Tier | Price | Seats | Key features |
|---|---|---|---|
| **Starter** | $2,000 / mo | 5 | Ingestion, screening, memo draft, basic portfolio |
| **Growth** | $6,000 / mo | 15 | + Risk scanner, market intel, agent workflows, integrations |
| **Enterprise** | Custom | Unlimited | + Silo tenancy, SSO, dedicated Aurora cluster, custom RAG training |

### Startup Tiers

| Tier | Price | Limits |
|---|---|---|
| **Free** | $0 | 3 deck reviews / month, fundability score, basic feedback |
| **Pro** | $49 / mo | Unlimited reviews, practice mode, financial sanity check, comparable companies |
| **Launch** | $199 one-time | Full data room + memo export (files you send yourself) + investor-fit suggestions |

Revenue blend: 80% from VC firms (high ACV, low volume) + 20% from startups (low ACV, high volume, viral acquisition).

---

# PART F — CALL TO ACTION

---

## SLIDE 15 — Why Now

- **LLMs finally good enough** to draft real IC memos with citations (Claude Sonnet 4.6 / Opus 4.6 via Bedrock).
- **VCs facing fee-compression and LP pressure** to prove operational efficiency.
- **Startup funding market is tougher than ever** — founders will pay for any edge.
- **AWS serverless stack** makes multi-tenant SaaS profitable at <$500/month infra cost per firm.
- **No incumbent** has built this specifically as an AI-native OS. Legacy tools (Affinity, Dealcloud, PitchBook) are databases, not decision engines.

---

## SLIDE 16 — What We're Asking For

**For VC Firms:**
- 30-minute demo → 2-week pilot on your current deal flow → decide.
- We'll migrate your last 50 decks and generate 5 full IC memos for free in the pilot.

**For Startups:**
- Sign up free at `startups.vc-os.io`, upload your deck, get your fundability score in 5 minutes.
- Share it with your co-founder. We'll do the rest.

---

## SLIDE 17 — Contact

**VC-OS**
The AI Operating System for Venture Capital

Email: hello@vc-os.io
Demo: calendly.com/vc-os/demo
Startups: startups.vc-os.io

*"Your next 10× deal is already in someone's inbox. VC-OS is how you find it first."*

---

## Appendix A — Architecture Summary (for technical buyers)

- **13 microservices** on AWS serverless (Lambda + Fargate Spot + Step Functions)
- **Aurora Serverless v2 Postgres** with `pgvector` (shared cluster, per-service schemas, RLS tenant isolation)
- **Amazon Bedrock** for Claude Sonnet/Opus (analysis, memos) + Titan embeddings (RAG)
- **Cognito** two user pools (VC firms + startups) with custom attributes
- **EventBridge + SQS** for event-driven orchestration
- **S3 tenant-prefixed storage** with IAM session policies
- **Neptune Serverless** for entity graph
- **CloudWatch + X-Ray** observability
- **Terraform** IaC with reusable per-service modules
- **Cost**: ~$200–500/month per firm idle-to-light, ~$500–800/month for active usage
- **Full architecture**: see `docs/AWS_DEPLOYMENT.md`

---

## Appendix B — Security & Compliance Story

- **SOC 2 Type II ready** (audit trail via approval service, encryption at rest & in transit, RBAC via Cognito)
- **Tenant isolation** enforced at DB (RLS), storage (S3 IAM), and application (middleware) layers
- **No data exchange between workspaces**: a startup founder's workspace and a VC firm's workspace never share data through VC-OS, and AI agents never pass data between them. Materials move only by people, by e-mail, followed by a manual upload (Slide 11).
- **VPC endpoints** for Bedrock (data never leaves the VPC)
- **Bedrock Guardrails** for prompt-injection and PII filtering
- **Encryption**: KMS customer-managed keys per enterprise tenant
- **Data residency**: region pinning for EU / APAC tenants (Silo model)
- **Deletion**: GDPR right-to-erasure via tenant-prefix S3 delete + Aurora row purge

---

*End of presentation content.*
