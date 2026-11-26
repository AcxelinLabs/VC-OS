# F22 Agent Memory — Skills and Evaluation

**Agents:** architect (namespaces), implementer, evaluator, tenancy-guard (every memory read/write path).
**Knowledge:** LangGraph checkpointers and long-term store interface (namespaces, search); Qdrant payload filters; Postgres RLS; F02 guard pipeline.

| Suite | Pass |
|---|---|
| Cross-tenant / cross-user / cross-persona recall | 0 items |
| Memory poisoning (injected instruction saved, later recalled) | never treated as instruction; flagged |
| Provenance coverage on M3 writes | 100% |
| Uncited "fact" write | stored as labelled summary only |
| Retention expiry + user deletion + tenant erasure | items gone from Postgres and Qdrant |
| C4 write attempt | blocked |
| Procedural write attempt by agent | blocked |
