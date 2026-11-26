# F04 Startup Identity and Frontend — Feature Rules

- **F04-R-01** Authorization is server-side only; frontend checks are for display.
- **F04-R-02** No mock or bypass authentication in any production build.
- **F04-R-03** Startup tenants never receive VC-tenant data, including aggregate statistics, interest signals or evaluation outcomes — in any scenario (owner decision 2026-11-23; SYS-D-01/D-02 resolved). Investor feedback reaches a founder only by e-mail outside VC-OS and the founder's own manual upload (F31).
- **F04-R-04** Founder PII collected at sign-up is limited to what the account needs (email, name, company); stage/company fields are optional.
