# F27 Document-Type-Aware Ingestion and Chunking — Plan

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G3 not yet approved

| Step | Content | Tasks | Exit check |
|---|---|---|---|
| 1. Unbreak the pipeline (P1) | columns + vocabulary + structure persistence + consumer query | T01–T04 | upload → Kafka → RAG index works on the compose stack |
| 2. Taxonomy decision | owner approves §2 taxonomy and first-release types | human | recorded |
| 3. Classification | PDF deck detection, classifier, user override | T05–T07 | classification accuracy recorded on golden set |
| 4. Chunkers | clause, statement, resume, email, hierarchical; slide PDF mode | T08–T12 | boundary tests per strategy |
| 5. Safety | C3 handling, injection per type | T13, T14 | redaction + injection suites |
| 6. Quality | per-type golden set + metrics; atomic re-index | T15, T16 | metrics table in TEST_RESULTS |

**Dependencies:** F01 (tenant scoping, migrations — done for T02), F02 (guards), F19 (classification task routing), SYS-T14 (event publishing) for the end-to-end test.
**Rollback:** registry falls back to the paragraph chunker per type behind a flag; columns are additive.
