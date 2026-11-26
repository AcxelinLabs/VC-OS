# F20 Agent Orchestration — Feature Rules

- **F20-R-01** Agents get models only from the F19 gateway adapters; direct provider classes in agent code are a Blocker.
- **F20-R-02** Tools are bound per agent at graph construction; models cannot add, rename or widen tools.
- **F20-R-03** Graph state stores identifiers and references, not document bodies or PII.
- **F20-R-04** Run context is immutable after start; no node may change tenant, persona or roles.
- **F20-R-05** Approve, publish, send, delete and external-communication actions sit behind an interrupt (F02-NR-11).
- **F20-R-06** Every new agent or tool is added to the AI inventory (F21) with owner and allow-list before it runs.
