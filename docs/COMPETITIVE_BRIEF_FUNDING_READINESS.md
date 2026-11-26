# Competitive Brief — Startup Funding-Readiness Checks vs. VC-OS

**Date:** 2026-11-14 (market data goes stale fast — re-verify before external use)
**Scope assumed:** I did not get answers to the skill's scoping questions, so I set it from your request: *products that perform a funding/investment-readiness check on a startup*, on both sides of the market (founder-facing readiness tools; VC-facing deal-screening tools), compared against VC-OS's **requirements** (what `docs/CUSTOMER_PRESENTATION.md` promises) and its **actual features** (what the codebase audit in `docs/GAP_ANALYSIS.md` found built). Decision it informs: product prioritization and positioning for the startup tier.

**Evidence quality — read this first.** Every competitor claim below comes from the vendor's own page or from search-result summaries; none is independently validated. Not covered: Visible.vc, Foundersuite, Slidebean, Gust (no usable results), Venture Intake (page returned HTTP 500; search snippet only), Growthsphere (page redirected to a different domain, not followed), Harmonic/Affinity (named only). Treat gaps as "not researched," not "absent."

---

## 1. Landscape

| Segment | Players (found) | What they do | Threat to VC-OS |
|---|---|---|---|
| **Direct — founder-side AI readiness scorers** | [Evalyze](https://www.evalyze.ai/), [Pitchera](https://pitchera.ai/), [SaaStr.ai](https://saastr.ai/pitch-deck-analyzer), [peachdeck](https://peachdeck.ai/), [Nautis](https://getnautis.com/features/fundraising/pitch-deck-analyzer), [IQ Pitch](https://iqpitch.com/), [DeckScore](https://deckscore.ai/), [GetReady.vc](https://www.getfreshventures.com/solutions/getready), [FundingPath.ai](https://app.fundingpath.ai/) | Upload deck → 0–100 (or 350–850) readiness score, slide feedback, red flags | **High** — this is exactly VC-OS's Startup Tier pitch (Slides 7–10), already crowded and mostly free-to-try |
| **Direct — VC-side screening / diligence** | [peachdeck for VCs](https://peachdeck.vc/), [PitchAI](https://pitchai.com/for/investors), [Venture Intake](https://ventureintake.com/), [Growthsphere](https://growthsphere.ai/venture-capital/), [Venture Diligence](https://venture-diligence.com/en/), [DiligenceGPT](https://dgpt.io/tools/deal-sourcing) | Score inbound decks against a fund thesis, rank pipeline, draft diligence memos | **Medium** — overlaps VC-OS's screening/memo; none seen combining the whole workflow |
| **Adjacent** | Harmonic, Grata, Sourcescrub, Affinity (sourcing/CRM data) | Pre-raise signals, private-company data, relationship CRM | Medium — own the *data* VC-OS lacks (see Gap 3) |
| **Substitutes** | Freelance consultants (Upwork "fundability certification" listings), Allied VC's free 10-question quiz, DIY scorecards | Human or checklist readiness reviews | Low, but they set a $0–$150 price anchor |

---

## 2. Competitor snapshots (founder-side, most relevant)

**Evalyze — closest analogue to VC-OS's startup tier.** Pre-seed→Series A. Startup Analyzer scores six areas (team, traction, problem-solution fit, competitive advantage, market, scalability/unit economics) on a **350–850 scale** vs. same-stage startups; Pitch Deck Coach (0–100 + slide-by-slide); **investor matching across 20,000+ investors** with AI-drafted outreach; claims training on **8,000+ funded raises**; optional managed fundraising. Pricing (vendor): Starter **free, 3 analyses/month**; Pro adds matching/coach/outreach (price not on page; a linked blog cites ~$12.5/month annual — unverified); managed tier flat fee, no success fee. Explicitly disclaims funding guarantees.

**Pitchera — lowest-friction deck scoring.** Score across ten areas; likely investor questions; paid reports. **Free** (score, missing slides, 3 questions); **$49** Deep Analysis (slide-level gaps/replacements, 1 re-check); **$149** VC-Ready Audit (10 investor questions with answer guidance, 2 re-checks). PDF only (≤50 MB), ~15-minute turnaround, no training on customer data, multi-pass pipeline + fact-check pass. Offers programme/VC versions.

**VC-side (peachdeck for VCs, PitchAI, Growthsphere, Venture Intake, Venture Diligence).** Thesis-weighted scoring, batch ranking, explained assessments, diligence-memo generation, source-referenced analysis. Strong **data-sovereignty messaging** (peachdeck: France, self-hosted, never trained on, deleted after analysis; Venture Diligence: German hosting). PitchAI claims 200+ decks/month at 10+ criteria. Vendor-claimed outcomes ("93% alignment with partner decisions," "60% less diligence time") are unverified.

---

## 3. Feature comparison

Ratings: **Strong / Adequate / Weak / Absent / n.s.** (not stated on vendor pages — unknown, not absent). "VC-OS today" = what the code does now (per `GAP_ANALYSIS.md`); competitor ratings are *claimed*.

| Capability (VC-OS requirement) | VC-OS today | Evalyze | Pitchera | VC-side screeners |
|---|---|---|---|---|
| **Deck scoring vs. a rubric, with reasoning** | Strong engine (weighted, configurable, `scorecard_engine.py`) — **VC-side only; no founder-facing flow** | Strong | Strong (10 areas) | Strong (thesis-weighted) |
| **Slide-by-slide fix guidance / improvement memo** | **Absent** (no "improvement" mode in memo service) | Strong | Strong (paid) | n.s. |
| **Multi-format intake (PDF/PPTX/XLSX/DOCX/EML)** | Strong parsers; **no screenshot/OCR** | n.s. | Weak (PDF only) | Adequate |
| **Financial-model normalization + anomaly check** | Adequate — KPI extraction works; **thresholds hardcoded, no stage benchmarks** | n.s. (unit economics inside score) | n.s. | n.s. |
| **Benchmark vs. funded companies at same stage** | **Absent** (no benchmark/comps dataset) | Strong (claimed 8,000+ raises) | n.s. | Weak |
| **Investor matching / warm intros** | **Absent** (matcher unbuilt) | Strong (20,000+ investors, outreach) | Absent | Weak (peachdeck investor-fit) |
| **Risk self-audit (cap table, contracts, compliance)** | Adequate — real analyzers, one-shot, no founder UI | n.s. | Absent | Weak–Adequate |
| **Market / competitive positioning report** | Adequate — Tavily + LLM; sizing is heuristic, no GitHub/HN signals | n.s. | n.s. | n.s. |
| **Practice / investor-Q&A prep** | **Absent** (simulator unbuilt) | n.s. | Adequate (static question lists + guidance) | Absent |
| **Progress tracking (fundability trajectory)** | **Absent** (eval has no outcome/score-history model) | n.s. | Weak (1–2 re-checks) | n.s. |
| **Two-sided outcome learning loop** | **Excluded by design** (owner decision 2026-11-23: each tenant learns only from its own outcomes; no founder↔VC data loop) | Absent (historical raises, not live outcomes) | Absent | Absent |
| **Citation-grounded IC memo generation** | Strong (citations real, JSON export only) | Absent | Absent | Adequate–Strong (Growthsphere, claimed) |
| **Portfolio monitoring + approval/audit trail** | Adequate–Strong (health scoring real; audit trail lacks document links; notifications are a placeholder) | Absent | Absent | Weak (Venture Intake CRM) |
| **Data residency / confidentiality guarantees** | **Weak** — direct Anthropic API; tenant isolation is app-layer only (no RLS); VPC/Guardrails/KMS claims in the deck are unbuilt | Adequate (no-training policy, opt-out) | Adequate (no-training, 60/180-day deletion) | Strong (EU-hosted, claimed) |
| **Free tier / self-serve onboarding** | **Absent** (no startup frontend, quota, or paywall) | Strong (free, 3/month) | Strong (free, no signup) | n/a |

---

## 4. Positioning

| | Claim | Message level |
|---|---|---|
| **VC-OS** | "One platform, two audiences"; AI-native OS; founder and VC workspaces kept strictly separate (the earlier "network effect" message was withdrawn 2026-11-23) | Category: AI operating system for VC. Proof points: 13 services, citations, audit trail |
| **Evalyze** | "AI that runs your fundraising" — improve what founders control; no guarantees | Category: fundraising agent. Proof: 8,000 raises, 20,000 investors |
| **Pitchera** | Faster, more consistent than a general chatbot; "before the meeting" | Category: deck analysis. Proof: repeatable multi-pass scores, shareable PDF |
| **VC-side tools** | Measurement, not a replacement for judgment; privacy-first | Category: screening copilot. Proof: scoring transparency, hosting |

**Unclaimed position (opportunity):** a *scoring rubric calibrated on real VC decisions*. Every competitor scores against generic or historical benchmarks; none claims to learn from live investment outcomes. VC-OS's design (Slide 11) points here — but see Threat 1.

---

## 5. Strengths, weaknesses, opportunities, threats

**Where competitors are genuinely strong:** founder-side scoring is fast, cheap, and mostly free to try; Evalyze owns an investor database and a credit-score-style number founders can remember; VC-side vendors lead on privacy posture.

**Where they are weak:** none found offering financial-model normalization, risk self-audit, or the full VC workflow (intake → entity graph → RAG → memo → approval → portfolio) in one system; Pitchera is PDF-only; all founder tools stop at "advice" and don't connect to a VC's actual pipeline.

**Opportunities**
1. **Financial sanity check + multi-format intake** — real VC-OS code, few visible competitors. Needs stage benchmarks (Gap D6) to be credible.
2. **Outcome-calibrated scoring** — unclaimed; requires the unbuilt `DealOutcome` model (Gap D9).
3. **Separation as a trust feature** — VC-OS serves both founders and VCs but never moves data between them. Founders e-mail what they choose and VCs upload it themselves (owner decision 2026-11-23; the former "founder→VC deal-flow channel" is withdrawn). That is a data-protection position a two-sided marketplace cannot offer.

**Threats**
1. **Commoditization of the headline feature.** Ten-plus tools score decks, several with Claude-class pipelines, many free. VC-OS's Free tier (3 reviews/month) is identical to Evalyze Starter's.
2. **Price pressure.** VC-OS Pro is planned at **$49/month**; Evalyze Pro is cited at ~$12.5/month; Pitchera sells a deep report for $49 *one-time*; IQ Pitch charges $8–$12 per deck.
3. **Data moat gap.** Evalyze claims 8,000+ raises and 20,000+ investors; VC-OS has neither dataset (comps seed and warm-intro matcher unbuilt).
4. **Trust gap with VC buyers.** Privacy-first vendors market sovereignty; VC-OS's own security claims (Appendix B) outrun the code.

**Nightmare scenario:** Evalyze or peachdeck adds VC-side screening and an outcome-feedback loop first — they'd own both sides with an investor dataset and a shipped founder product while VC-OS is still building its startup frontend.

---

## 6. Strategic implications

| Decision | Recommendation |
|---|---|
| **Build first** | (1) `DealOutcome` + outcome-calibration (Gap D9) — it's the only defensible differentiator and currently doesn't exist. (2) Improvement-memo mode + startup frontend (already scheduled) so the free tier ships at parity. (3) Stage benchmark table (replaces hardcoded thresholds) — turns "financial sanity check" from a claim into an edge. |
| **Achieve parity, don't differentiate** | Deck scoring and slide feedback. Ship them as an acquisition funnel, not a revenue line. |
| **Deprioritize** | LinkedIn-based founder checks (legal risk already flagged in ADR-5); investor-CRM-lite and LP reporting until the core loop works. |
| **Pricing** | Revisit the $49 Pro anchor: either bundle clear extras competitors lack (financial model check, risk self-audit, practice mode) or reposition around the "Launch $199" data-room export package (files the founder sends themselves). Don't compete on the score itself. |
| **Messaging** | Soften "the **only** platform" (Slide 11) and "no incumbent has built this" (Slide 15) — founder-side competitors plainly exist and Evalyze already pairs readiness scoring with investor matching. Lead with the closed loop and VC-grade rubric instead. Do **not** use Appendix B security claims (VPC endpoints, Guardrails, per-tenant KMS, RLS) with VC buyers until implemented — competitors are winning on that axis. |
| **Monitor** | Evalyze (investor dataset, any VC-side move), peachdeck (founder + VC dual product), Pitchera programme/VC versions, Harmonic/Affinity moves into scoring, pricing changes on all three. |

---

## 7. Caveats

- Vendor-reported figures (benchmarks, investor counts, alignment rates) are unverified; no independent reviews (G2/Capterra) or customer feedback were reviewed.
- Pricing is as shown on vendor pages or search summaries on 2026-11-14; Evalyze's Pro price came from a linked blog, not its pricing page.
- "VC-OS today" ratings reflect the 2026-07-13 code audit; features may have changed since.
- This brief was not checked against any internal win/loss data or sales-call feedback (none available in this session).
