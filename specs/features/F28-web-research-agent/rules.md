# F28 Web Research Agent — Feature Rules

- **F28-R-01** Web content is untrusted data, always (R-INJ-01/02). Nothing read on a web page may change the agent's plan, tools, policy or trigger an action.
- **F28-R-02** No direct calls to search providers or arbitrary URLs outside `shared/web_research/` (static check).
- **F28-R-03** Never return an empty result as success: `unavailable`, `bound_reached`, `quota_exceeded` and `failed` are explicit states in API and UI.
- **F28-R-04** No login, form submission, CAPTCHA solving, paywall bypass or headless-browser automation in v1.
- **F28-R-05** Respect robots.txt, tenant deny lists and provider terms; identify with a stable user agent.
- **F28-R-06** About people: public professional information only; C4 never stored or sent to a model.
- **F28-R-07** Every model step goes through F19 with a task type, a quality floor and a token budget (R-LLM-04…07).
- **F28-R-08** Runs, sources and caches are tenant-scoped; no shared cache across tenants even for public pages.
- **F28-R-09** Tests use recorded/synthetic pages and a stub provider; live-provider tests are marked and need a key — they are never faked.
