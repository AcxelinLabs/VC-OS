# F10 Financial Benchmarks — Skills and Evaluation

**Agents:** implementer; evaluator; evidence-auditor (source/licence records).
**Knowledge:** anomaly detector [code: services/financial/app/core/anomaly_detector.py]; percentile statistics; data licensing basics.

| Suite | Pass |
|---|---|
| TC-GAP-D6-01…03 | 3/3 |
| Existing anomaly tests (fallback) | 9/9 |
| Loader rejects rows missing source/licence/date | 100% |
| Output carries basis + source + date | 100% |
