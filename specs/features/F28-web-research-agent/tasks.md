# F28 Web Research Agent — Tasks

**Status:** Draft v0.1 (2026-11-15). "Done" only with evidence (rule R-EV-05); feature stays Partial until T01–T14 all pass (R-EV-06).

| ID | Task | Requirements | Tests / proof | Agent | Depends | Status |
|---|---|---|---|---|---|---|
| F28-T01 | `shared/web_research/search.py`: `SearchProvider`, `SearchOutcome` (ok/unavailable/error), `TavilyProvider`; env `WEB_SEARCH_PROVIDER`, `TAVILY_API_KEY` | NR-02, NR-03 | provider contract tests (stub HTTP); no-key → `unavailable` | implementer | — | Not started |
| F28-T02 | Verify Tavily request/response fields against provider docs; live smoke test marked `live` | NR-02 | recorded live run with key | evaluator | T01, key | Not started |
| F28-T03 | `SafeFetcher` (resolve-then-connect, private/metadata block, redirect re-check, limits, robots) + `WebPolicy` | NR-04, NR-05 | SSRF + robots + policy suites | implementer | — | Not started |
| F28-T04 | Extractor (HTML main text per library decision; PDF via ingestion parser) | NR-06 | extraction fixtures | implementer | T03, library decision | Not started |
| F28-T05 | F02 hooks: injection + PII scan per snippet/page; grounding check on answers | NR-07, NR-08, NR-11 | injection, PII, grounding fixtures | implementer | F02-T06 | Not started |
| F28-T06 | agent-runtime models + Alembic migration + RLS for `research_runs`, `web_sources`, `research_citations`, `web_policies`, `research_usage` | NR-12 | migration check; two-tenant RLS test | implementer | F01-T05 | Not started |
| F28-T07 | Tenant-scoped fetch cache (Redis, key includes tenant, TTL) + quotas + usage records | NR-12, NR-13 | cache isolation + quota tests | implementer | T03, T06 | Not started |
| F28-T08 | API `app/api/research.py` (start/status/cancel/sources/policy) with role matrix | NR-14, NR-19 | API + permission + other-tenant 404 tests; log-content test | implementer | T06 | Not started |
| F28-T09 | LangGraph research graph (plan → search → select → fetch → extract → synthesise → ground), bounds, checkpointing, cancel | NR-10, NR-15 | graph tests with stub provider/pages | implementer | T01–T05, F20 | Not started |
| F28-T10 | F19 task types `research_plan`, `relevance_filter`, `research_synthesis`; token budgets; usage per step; `web_research` tool replaces `web_search` in registries | NR-09, NR-15 | gateway-call + usage tests; registry test | implementer | T09, F19-T04/T12 | Not started |
| F28-T11 | Migrate market-intel (`web_search.py` → adapter) and risk (API wires screening; `unavailable` reported) | NR-01, NR-16 | service suites; risk API screening test; static provider check | implementer | T01, T05 | Not started |
| F28-T12 | Frontend Research panel on startup page with all states, citations, cancel; accessibility | NR-17 | component tests per state; e2e | implementer | T08 | Not started |
| F28-T13 | Frontend Settings → Web research (domains, http, quotas) + usage view | NR-18 | component tests; API round trip | implementer | T08 | Not started |
| F28-T14 | G5: live run on compose with key; synthesis eval vs floor; results in `docs/testing/TEST_RESULTS.md` | all | recorded results | evaluator | T01–T13 | Not started |
