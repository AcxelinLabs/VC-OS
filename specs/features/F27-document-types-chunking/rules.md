# F27 Document-Type-Aware Ingestion and Chunking — Feature Rules

- **F27-R-01** One doc-type vocabulary (`shared/documents/types.py`); string literals for types elsewhere are a CI failure.
- **F27-R-02** Chunkers never split a table row, a legal clause, a resume entry or a slide.
- **F27-R-03** Contact details from resumes and holder details from cap tables are never embedded or sent to a model unless a task explicitly needs them and F19 allows it.
- **F27-R-04** When classification confidence is low, treat the document with the stricter data class.
- **F27-R-05** Fixtures for every type are synthetic — no real decks, resumes or term sheets in the repository.
