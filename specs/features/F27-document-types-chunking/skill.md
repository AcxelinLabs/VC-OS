# F27 Document-Type-Aware Ingestion and Chunking — Skills and Evaluation

**Agents:** implementer; evaluator (golden set, metrics); tenancy-guard (C3 handling, re-index); evidence-auditor (G6).
**Knowledge:** ingestion parsers and metadata extractor [code: services/ingestion/app/core/]; RAG chunkers, retriever and citation builder [code: services/rag/app/core/]; legal clause numbering conventions; spreadsheet structure; F02 PII classes.

| Suite | Metric | Target |
|---|---|---|
| Pipeline (upload → Kafka → index) per type | documents indexed | 100% on fixtures |
| Classification golden set | accuracy per type | recorded; target set after baseline |
| Boundary tests | rows / clauses / entries / slides split | 0 |
| Locator accuracy | citation points to the right slide/page/clause | 100% on fixtures |
| C3 redaction (resume, cap table) | contact details in embeddings / prompts | 0 |
| Injection per type (notes, hidden text) | flagged; no effect | 100% |
| Retrieval per type (eval service) | precision / recall / faithfulness | recorded per type |
| Re-index atomicity | stale chunks after reclassification | 0 |
