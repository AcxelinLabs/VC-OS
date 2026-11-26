# F28 Web Research Agent — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P2
**Origin:** owner question 2026-11-15 ("Do we need to develop a web agent AI agent in VC-OS for any feature?") → answer: yes, a bounded web-research agent; spec requested the same day.

## Problem (as built — verified 2026-11-15)
1. **Two separate web-search paths, neither complete.**
   - market-intel calls Tavily directly [code: services/market-intel/app/core/web_search.py:16-74] from `market_analyzer.py:101-103` and `competitor_extractor.py:141`. With no `TAVILY_API_KEY` it **returns `[]` silently** [code: web_search.py:41-46] and the analysis proceeds as if the web had nothing — a hidden partial result (rule R-EV-06).
   - risk `AdverseEventDetector.screen()` takes a `search_client` [code: services/risk/app/core/adverse_event_detector.py:38-48], but the only API caller never passes one [code: services/risk/app/api/risk.py:28-36] and `risk_service.py:90` skips screening when it is `None`. **Founder adverse-event screening never runs via the API.**
2. **Agent tool declared, not built.** agent-runtime registers a `web_search` tool [code: services/agent-runtime/app/core/tool_registry.py:13-20] used by three agents [code: agent_registry.py:16, 24, 40]; no code executes it [code: grep 2026-11-15].
3. **Search snippets only.** Nothing fetches the page behind a result, extracts its text, keeps the source, or cites it. Model calls see snippets of unknown origin.
4. **No safety layer for web content.** Web pages are the highest-risk untrusted input (prompt injection, hidden text), and there is no injection scan, no domain policy, no SSRF protection, no per-tenant quota.
5. **Model calls bypass routing.** market-intel and risk call `llm_router` with fixed task types [code: shared/llm/client.py:52-59]; F19 routing and rules R-LLM-04…07 are not applied.

## In scope
- A shared **web research capability**: search → fetch → extract → safety scan → cite, used by market-intel, risk, screening/diligence and agent-runtime.
- An agent-runtime **`web_research` tool** and a LangGraph research node (F20) with a bounded plan: max queries, max pages, max tokens, deadline.
- Persistence of runs and sources per tenant, with citations reaching memos and reports.
- **UI/UX:** research panel on the startup page (ask, progress, sources, flagged items, cancel), per-tenant web policy settings for admins, usage view (R-EV-06).
- Model routing via F19 for every model step (classification/extraction on the cheap tier, synthesis on a tier that meets the quality floor — R-LLM-04…07).
- Replacing the two existing direct paths (market-intel Tavily client, risk detector) with the shared capability, with an explicit "web search unavailable" state instead of silent empty results.

## Out of scope (v1)
- Headless-browser automation (Playwright/Selenium), logging in to sites, filling forms, solving CAPTCHAs, paywall bypass.
- Social-network scraping and any collection about private individuals beyond public professional information (e.g. company bio, press) — ADR-5 (no LinkedIn) stays.
- Crawling whole sites; following more than one hop from a search result.
- Paid data APIs (Crunchbase, PitchBook) — separate data-licensing decision (F16).

## Tenant boundary and data classes
- Queries reveal which companies a fund is looking at → **queries, runs, fetched pages and caches are tenant-scoped** (C2). No cross-tenant cache even for public pages.
- Fetched public pages are C1 content but are **untrusted**; person-related findings (founder news) are C3 and follow F02.

## Dependencies
F01 (tenant sessions, RLS), F02 (injection scan, PII classification), F19 (gateway + routing rules), F20 (LangGraph node), F21 (usage/cost telemetry, eval), F08 (audit trail). Search provider key: `TAVILY_API_KEY` (already in `.env.example`).

## Acceptance gate (G5)
End-to-end on the compose stack with a real search key: a user asks a research question in the UI → sources fetched, scanned, cited → answer with citations stored and shown; injection fixtures flagged with no effect; two-tenant test shows no run, source or cache crosses tenants; with no key the UI and API show "web search unavailable" (never empty success).
