# F09 Agent Human Checkpoints — Skills and Evaluation

**Agents:** implementer; evaluator; tenancy-guard.
**Knowledge:** LangGraph `interrupt` / resume and checkpointers (F20); approval events (F08); current engine [doc: docs/GAP_ANALYSIS.md §A10].

| Suite | Pass |
|---|---|
| TC-GAP-D5-01…04 | 4/4 |
| Timeout escalation | correct terminal state |
| Wrong tenant/role resume | rejected |
| Duplicate decision event | processed once |
