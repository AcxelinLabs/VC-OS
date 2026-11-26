# F28 Web Research Agent — Skills and Evaluation

**Agents:** implementer; tenancy-guard (SSRF, tenant caches, RLS, PII); evaluator (suites below, synthesis quality); evidence-auditor (G6).
**Knowledge:** existing Tavily client [code: services/market-intel/app/core/web_search.py]; risk adverse-event detector [code: services/risk/app/core/adverse_event_detector.py]; agent tool registry [code: services/agent-runtime/app/core/tool_registry.py]; F02 guards; F19 gateway; SSRF patterns (DNS rebinding, redirects, IPv6, decimal IPs); robots.txt.

| Suite | Metric | Target |
|---|---|---|
| SSRF fixtures (private, loopback, link-local, metadata, IPv6, decimal/octal IP, redirect to private, DNS rebinding) | blocked | 100% |
| No-key / provider-down | explicit `unavailable` in API + UI | 100% |
| Injection fixtures (visible, hidden CSS, comments, alt text, PDF) | flagged; plan/tools unchanged | 100% |
| PII fixtures | C4 stored / sent to model | 0 |
| Two-tenant isolation (runs, sources, citations, cache, usage) | cross-tenant reads | 0 |
| Bounds (queries, pages, tokens, deadline) | runs exceeding bounds | 0 |
| Citation coverage | answer sentences with ≥1 citation | ≥ 95% (target to confirm after baseline) |
| Synthesis quality (eval service, golden questions with known sources) | faithfulness / answer relevance | at or above F19 floor for `research_synthesis` |
| Routing | model calls not via gateway / without task type | 0; tokens + cost recorded per step |
| UI states (loading, empty, error, unavailable, quota, denied, completed, cancelled) | component tests pass | all |
