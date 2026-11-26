# F26 Cross-Document Consistency — Skills and Evaluation

**Agents:** implementer, evaluator, tenancy-guard, evidence-auditor.
**Knowledge:** structured extraction with LLMs; unit/period normalisation; financial KPI extractor [doc: docs/GAP_ANALYSIS.md §D6].

| Suite | Pass |
|---|---|
| Planted contradictions (golden set) | recall and precision recorded; targets set after baseline |
| Quote verification | 100% of kept claims have verbatim quotes |
| Normalisation cases | 100% |
| Neutral wording | 100% |
| Isolation | 0 cross-startup/tenant comparisons |
