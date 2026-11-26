# F28 Web Research Agent — Plan

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G3 not yet approved

| Step | Content | Tasks | Exit check |
|---|---|---|---|
| 1. Decisions | providers, extraction library, quotas, screening notice | human | recorded in requirements §3 |
| 2. Safe foundations | provider interface + explicit unavailable state; SSRF-safe fetcher; policy; extraction | T01–T04 | SSRF suite 100% blocked; no-key path returns `unavailable` |
| 3. Safety hooks | injection + PII scan on every source; grounding | T05 | injection fixtures flagged, no behaviour change |
| 4. Data + API | tables + RLS + endpoints + quotas | T06–T08 | API + two-tenant tests pass |
| 5. Agent | LangGraph research graph, routing via F19, `web_research` tool | T09–T10 | graph test with recorded usage per step |
| 6. Service migration | market-intel and risk use the capability | T11 | service suites pass; risk API runs screening |
| 7. UI/UX | research panel, settings, usage view | T12–T13 | component + e2e tests for every state |
| 8. Verification | live run with key on compose; eval of synthesis quality | T14 | G5 record in TEST_RESULTS |

**Dependencies:** F01-T05/T06 (RLS, roles), F02-T06 (injection detector), F19-T04/T11/T12 (gateway, floors, selector), F20 (LangGraph), F21 (usage telemetry).
**Rollback:** feature flag `WEB_RESEARCH_ENABLED`; tables additive; market-intel adapter keeps its interface.
**Status rule:** F28 stays **Partial** until every step including UI/UX passes (R-EV-06).
