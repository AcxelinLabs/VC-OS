# F11 Connectors and OCR — Skills and Evaluation

**Agents:** implementer; evaluator; tenancy-guard (token storage, job context).
**Knowledge:** Gmail/Drive APIs and OAuth scopes; Tesseract or the chosen vision model; ingestion parsers [doc: docs/GAP_ANALYSIS.md §D1].

| Suite | Pass |
|---|---|
| TC-GAP-D1-01…05 | 5/5 |
| Token isolation across tenants | 0 cross-use |
| Connector logs free of subjects/senders/content | 0 findings |
| Hidden-text fixture flagged | 100% |
