# F19 Model Gateway and Routing — Feature Rules

- **F19-R-01** No model id literals in code outside `config/llm/models.yaml` (CI check).
- **F19-R-02** Policy changes are pull requests with updated table tests and a policy version bump; never edited in production.
- **F19-R-03** Deny by default; a new task type is unusable until a policy rule names it.
- **F19-R-04** Request context is built server-side from the verified token and tenant settings — never from client-provided persona, role, plan or task values.
- **F19-R-05** Fallbacks never relax hosting or data-class constraints.
- **F19-R-06** API keys never appear in prompts, logs, traces, errors, test fixtures or the frontend bundle.
- **F19-R-07** Benchmarks or quality claims about a model are recorded only from VC-OS's own evaluation runs (F21), with dates — not copied from vendor marketing.
