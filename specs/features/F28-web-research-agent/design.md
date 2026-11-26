# F28 Web Research Agent — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

## 1. Flow
```
UI Research panel / agent / market-intel / risk
  → agent-runtime  POST /v1/research/runs  (tenant from token, role check, quota check)
  → ResearchRun (status=queued) → LangGraph research graph (checkpointed, F20):
      plan      : F19 task "research_plan"  (cheap tier ≥ floor)  → ≤ N queries
      search    : SearchProvider (Tavily)   → snippets → F02 injection scan
      select    : F19 task "relevance_filter" (cheap tier)  → ≤ M URLs
      fetch     : SafeFetcher (SSRF guard, robots, policy, limits, tenant cache)
      extract   : HTML main-text / PDF parser → F02 injection + PII scan → WebSource rows
      synthesise: F19 task "research_synthesis" (tier ≥ synthesis floor), sources as delimited data
      ground    : F02 grounding check → drop/mark uncited sentences → escalate once if it fails (F19-NR-17)
  → ResearchRun (status=completed | failed | cancelled | unavailable | bound_reached)
  → event vc.research.completed {tenant_id, run_id}  → memo / risk / market-intel consumers
```

## 2. Components
| Component | Location | Notes |
|---|---|---|
| `SearchProvider` protocol + `TavilyProvider` | `shared/web_research/search.py` | returns `SearchOutcome{status: ok/unavailable/error, reason, results}` — never a bare `[]` (NR-03) |
| `SafeFetcher` | `shared/web_research/fetch.py` | httpx with custom transport: resolve → block private ranges → connect to the checked IP; redirect hops re-checked; size/time/content-type limits; robots cache |
| `Extractor` | `shared/web_research/extract.py` | HTML main text (library per decision), PDF via ingestion parser module |
| `WebPolicy` | `shared/web_research/policy.py` | tenant allow/deny lists, http flag, quotas |
| Research graph + tool | `services/agent-runtime/app/research/` | LangGraph nodes above; `web_research` tool replaces declared `web_search` |
| Models | agent-runtime: `research_runs`, `web_sources`, `research_citations`, `web_policies`, `research_usage` (all `TenantAwareBase` + RLS) | Alembic migration |
| API | `services/agent-runtime/app/api/research.py` | NR-14 endpoints; `get_tenant_db` |
| Service adapters | market-intel `web_search.py` → thin adapter over shared capability; risk API wires the client | NR-16 |
| Frontend | `frontend/` startup page Research panel; Settings → Web research; Usage view | NR-17, NR-18 |

## 3. Data model (proposed)
- `research_runs(id, tenant_id, startup_id NULL, requested_by, question, status, bound_hit, answer_md, model_usage_json, started_at, finished_at)`
- `web_sources(id, tenant_id, run_id, url, final_url, domain, title, published_at, fetched_at, content_hash, text, injection_flags_json, pii_flags_json)`
- `research_citations(id, tenant_id, run_id, source_id, sentence_index, quote)`
- `web_policies(tenant_id PK, allow_domains[], deny_domains[], allow_http bool, searches_per_day, pages_per_day)`
- `research_usage(id, tenant_id, run_id, day, searches, pages, input_tokens, output_tokens, cached_tokens, cost_usd)`

## 4. Model routing (rules R-LLM-04…07)
| Step | F19 task type | Selection | Budget |
|---|---|---|---|
| Query planning | `research_plan` | cheapest model ≥ floor | ≤ 1k input / 300 output tokens |
| Relevance filter | `relevance_filter` | cheapest ≥ floor (local model allowed) | snippets only, no full pages |
| Synthesis | `research_synthesis` | cheapest ≥ synthesis floor | top passages within context budget, not whole pages |
| Grounding check | `grounding_check` (F02) | cheapest ≥ floor | answer + cited passages |
System prompts and tool definitions are stable prefixes → provider prompt caching. Floors come from F19-T11 eval runs; none are assumed.

## 5. Threat model
| Threat | Mitigation |
|---|---|
| Prompt injection in pages/snippets steering the agent | F02 scan, delimited data, no tool/plan change from content, privileged actions need a human (R-INJ-01…03) |
| SSRF to internal services or cloud metadata | resolve-then-connect to vetted IP, private/link-local/metadata blocked, redirect re-check (NR-04) |
| Cross-tenant leakage of research interest | tenant-scoped runs, sources, caches, RLS (NR-12) |
| Collecting personal data beyond purpose | public professional info only; C4 dropped; retention per F02 |
| Cost blow-up | per-run bounds + per-tenant quotas + usage records (NR-10, NR-13) |
| Silent partial results | explicit `unavailable` / `bound_reached` states end to end (NR-03, NR-10) |
| Copyright | store extracted text for citation/grounding only; UI shows short quotes + links, not full pages |

## 6. Traceability
NR-01→§2 shared module · NR-02/03→SearchProvider · NR-04/05→SafeFetcher, WebPolicy · NR-06→Extractor · NR-07/08/11→F02 hooks · NR-09→§4 · NR-10→graph bounds · NR-12/13→§3 + RLS · NR-14→API · NR-15→graph/tool · NR-16→adapters · NR-17/18→frontend · NR-19→logging.
