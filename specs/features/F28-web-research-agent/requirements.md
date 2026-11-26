# F28 Web Research Agent — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F28-PR-01 | Market intelligence from web search (competitors, market size, trends) | market-intel service | Partial — Tavily snippets only; silent `[]` without key | [code: services/market-intel/app/core/web_search.py:41-46] |
| F28-PR-02 | Adverse-event screening of founders | risk service | Not reachable — API passes no search client | [code: services/risk/app/api/risk.py:28-36], [code: services/risk/app/core/risk_service.py:90] |
| F28-PR-03 | Agents can call a `web_search` tool | agent-runtime registry | Not built — declared only | [code: services/agent-runtime/app/core/tool_registry.py:13-20] |
| F28-PR-04 | Real-time market signals (GitHub, HN) | F12 | Spec only | specs/features/F12-market-intel-signals |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F28-NR-01 | THE SYSTEM SHALL provide one web-research capability (search, fetch, extract, scan, cite) used by market-intel, risk, screening and agent-runtime; no service SHALL call a search provider directly. | Static check: provider URLs/clients only in the shared module |
| F28-NR-02 | THE SYSTEM SHALL support search providers behind one interface, configured by env (`WEB_SEARCH_PROVIDER`, provider key); v1 provider: Tavily. | Provider contract tests; live smoke test with key |
| F28-NR-03 | IF no provider key is configured or the provider fails, THEN THE SYSTEM SHALL return an explicit `unavailable` status with a reason to the caller and UI, and SHALL NOT present an empty result as success. | Tests: no key → status `unavailable`; UI shows the state |
| F28-NR-04 | WHEN fetching a URL, THE SYSTEM SHALL allow only `https` (and `http` only if the tenant policy allows), SHALL resolve DNS and block private, loopback, link-local and metadata addresses (SSRF), SHALL follow at most 3 redirects re-checking each hop, and SHALL enforce size (default 5 MB), time (default 15 s) and content-type limits (HTML, PDF, plain text). | SSRF fixture suite (127.0.0.1, 169.254.169.254, 10/8, IPv6 loopback, redirect to private) all blocked |
| F28-NR-05 | THE SYSTEM SHALL honour robots.txt for its user agent and a per-tenant domain allow/deny list; deny wins. | robots + policy tests |
| F28-NR-06 | THE SYSTEM SHALL extract main text from HTML (boilerplate removed) and PDF (existing ingestion parser), keep title, URL, fetch time, content hash and published date when present. | Extraction fixtures |
| F28-NR-07 | THE SYSTEM SHALL scan every fetched page and every search snippet with the F02 injection detector before any model sees it, SHALL wrap web text as delimited untrusted data (R-INJ-02), and SHALL record flags per source; flagged content SHALL NOT change tool selection, plans or privileged actions. | Injection fixtures (visible, hidden CSS text, HTML comments, alt text) flagged; agent behaviour unchanged |
| F28-NR-08 | THE SYSTEM SHALL classify extracted text for personal data (F02) and SHALL keep only public professional information about individuals; C4 data SHALL be dropped before storage or model use. | PII fixtures |
| F28-NR-09 | Every model step SHALL go through the F19 gateway with a declared task type and token budget: query planning and relevance filtering on the cheapest tier meeting the floor; synthesis on a tier meeting the synthesis floor; escalation per F19-NR-17 (rules R-LLM-04…07). | Gateway-call tests per step; usage records present |
| F28-NR-10 | THE SYSTEM SHALL bound each run: max queries (default 5), max pages fetched (default 10), max input tokens, deadline (default 120 s); a run that hits a bound SHALL stop and report which bound. | Bound tests |
| F28-NR-11 | Every claim in a research answer SHALL cite at least one stored source (URL + fetch time + quote span); uncited sentences SHALL be removed or marked unsupported (grounding check, F02). | Grounding test; citation coverage metric |
| F28-NR-12 | THE SYSTEM SHALL store runs and sources per tenant (tables with `tenant_id`, RLS per F01) and SHALL cache fetches per tenant only (key includes tenant id, TTL default 24 h). | Two-tenant tests: run, source, cache isolation |
| F28-NR-13 | THE SYSTEM SHALL enforce per-tenant quotas (searches/day, pages/day) and record usage and cost per run (F21). | Quota tests; usage record |
| F28-NR-14 | THE SYSTEM SHALL expose: `POST /v1/research/runs` (start, async), `GET /v1/research/runs/{id}` (status, answer, citations), `POST /v1/research/runs/{id}/cancel`, `GET /v1/research/runs/{id}/sources`, `GET|PUT /v1/research/policy` (admin), all tenant-bound; roles: analyst/partner/admin may run, viewer may read, admin may edit policy. | API tests incl. permission matrix and 404 for other tenant's run |
| F28-NR-15 | THE SYSTEM SHALL provide the `web_research` agent tool and a LangGraph research node with checkpointing (F20) that agents in `agent_registry.py` use instead of the declared-only `web_search`. | Agent test runs the tool through the graph |
| F28-NR-16 | market-intel and risk SHALL use the capability (NR-01); the risk API SHALL run adverse-event screening when founder names are supplied and SHALL report `unavailable` when web research is unavailable. | Service tests; risk API test shows screening ran |
| F28-NR-17 | **UI:** the startup page SHALL have a Research panel — question input, run progress (queued/searching/fetching/synthesising), answer with inline citations, source list with domain, date, flags, cancel button, and states for loading, empty, error, unavailable, quota exceeded and permission denied; keyboard accessible with labelled controls. | Frontend component tests per state; e2e test |
| F28-NR-18 | **UI:** admins SHALL have a Web Research settings page (allow/deny domains, http allowed, quotas) and a usage view (runs, pages, tokens, cost per period). | Frontend tests; API round trip |
| F28-NR-19 | THE SYSTEM SHALL log run events without page content or query text in logs (query text stored only in the tenant's run record). | Log-content test |

## 3. Open items
- `[DECISION NEEDED]` Additional search providers (e.g. Brave Search API, Bing replacement, SerpAPI) — each adds a key and terms of use.
- `[DECISION NEEDED]` HTML extraction library (`trafilatura` vs `readability-lxml`); licence check before adding.
- `[DECISION NEEDED]` Default quotas per plan tier (ties to F06 billing).
- `[DECISION NEEDED]` Whether founder adverse-event screening needs a notice/consent step for the screened people (jurisdiction-dependent; legal review).
- `[UNVERIFIED]` Tavily request/response fields beyond those already used in `web_search.py` (`results[].url/title/content/score`) — verify against provider docs in T02.
