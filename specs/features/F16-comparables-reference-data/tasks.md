# F16 Comparables Reference Data — Tasks

**Status:** Draft v0.1 (2026-11-15) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F16-T01 | Data source + licence decision record | NR-03 | approved record | human | — |
| F16-T02 | `reference` schema, read-only grants, Qdrant/Neo4j reference namespaces | NR-01 | write-denied tests | implementer | F01-T06 |
| F16-T03 | ETL with provenance and personal-data limits | NR-02, NR-03, NR-05 | completeness + schema tests | implementer | T01, T02 |
| F16-T04 | Lineage check (no tenant inputs) | NR-04 | lineage test | evaluator | T03 |
| F16-T05 | Correction/takedown process | NR-06 | process test | implementer | T03 |
