# F16 Comparables Reference Data — Skills and Evaluation

**Agents:** implementer; evaluator; tenancy-guard (grants, lineage); evidence-auditor (licence records).
**Knowledge:** Postgres schemas/grants; entity canonicalizer [doc: docs/GAP_ANALYSIS.md §E]; data licensing.

| Suite | Pass |
|---|---|
| Tenant role write to `reference` | denied |
| Provenance completeness | 100% |
| Lineage (no tenant-derived rows) | 100% |
| Takedown flow | record removed/versioned + audit |
