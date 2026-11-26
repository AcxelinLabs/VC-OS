# F04 Startup Identity and Frontend — Skills and Evaluation

**Agents:** implementer (T01–T10), evaluator, tenancy-guard on every diff; evidence-auditor at G6.
**Knowledge:** Keycloak realms, self-registration, email verification, protocol mappers [code: infrastructure/keycloak/realm-export.json]; keycloak-js [code: frontend/src/lib/auth.tsx]; Next.js rewrites [code: frontend/next.config.mjs]; F01 sandbox rules; F19 routing context.

| Suite | Pass |
|---|---|
| Token claims (startup vs VC) | correct tenant_id + tenant_class |
| Persona 403s (TC-SEC-03, 04) | 100% |
| Forged token (TC-SEC-07) | rejected |
| Build check (no mock auth) | 0 findings |
| Consent before upload | enforced |
| Deletion (TC-SEC-08 sandbox) | all stores empty for tenant |
| E2E sign-up → upload → feedback (TC-E2E-02) | pass |
