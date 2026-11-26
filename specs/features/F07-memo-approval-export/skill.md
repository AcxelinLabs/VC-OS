# F07 Memo Approval and Export — Skills and Evaluation

**Agents:** implementer; evaluator; tenancy-guard; evidence-auditor (G6 — update Slide 4 #7 status).
**Knowledge:** memo router and models [doc: docs/GAP_ANALYSIS.md §D2]; approval queue [code: frontend/src/lib/api.ts:70-82]; realm roles.

| Suite | Pass |
|---|---|
| TC-GAP-D2-01…05 | 5/5 |
| Export formats (md, pdf) with citations | pass |
| Cross-tenant export | 0 access |
| Non-partner approval | 403 |
