# F30 Fund Policy Documents — Feature Rules

- **F30-R-01** A policy is data, never instructions. System prompts and guard rules are fixed in code; no tenant input (policy, prompt, document, web page, tool output) can change them.
- **F30-R-02** Only the policy API, called by the owning workspace's admin/partner, can create a policy version; only the approval queue (a different admin/partner) can activate it.
- **F30-R-03** `doc_type=fund_policy` is reserved: classifiers, ingestion of other uploads, web research and agents never assign it.
- **F30-R-04** Retrieval of policy clauses is tenant-bound (RLS + Qdrant tenant filter) and scope-checked; a startup's evidence and the fund's policy are retrieved and cited separately.
- **F30-R-05** A policy never changes the numeric score (D2); it only adds a cited policy-fit section.
- **F30-R-06** Every evaluation records the policy versions it used; a superseded version stays readable for audit, but is never retrieved again.
- **F30-R-07** Append-only: no route deletes, retires or removes a policy or version (tenant or platform). Retention never touches policies; only whole-tenant erasure does (D8).
- **F30-R-08** Platform admins own platform-wide policies only; they never read or write a tenant's fund policy (D6).
- **F30-R-09** Startup tenants only add documents; anything used in an evaluation is immutable for them, and they can change no policy, guardrail, evaluation, harness, prompt or deleting setting (D7).
