# F21 AI Governance, Observability, LLMOps and MLOps — Feature Rules

- **F21-R-01** Observability data is tenant data: tenant-tagged, access-controlled, retention-limited.
- **F21-R-02** Content capture in traces is off by default; turning it on is a per-tenant, logged decision.
- **F21-R-03** No production prompt, model, policy, guard, agent or tool change without linked eval evidence and a named approver.
- **F21-R-04** Model and prompt quality claims in docs come only from recorded VC-OS evaluation runs (dated, with dataset version).
- **F21-R-05** No statement of compliance or certification (SOC 2, ISO 42001, EU AI Act, HIPAA) appears in product or sales docs without a completed external assessment on file.
- **F21-R-06** Hosted third-party observability or evaluation services may receive tenant data only after a data-processing review is approved.
