# F03 Deal-Outcome Tracking — Skills and Evaluation

## Agents
| Step | Owner | Reviewers |
|---|---|---|
| Verification (T01) | `vcos-evidence-auditor` | `vcos-architect` |
| Code (T02–T07) | `vcos-implementer` | `vcos-evaluator`, `vcos-tenancy-guard` |
| Verification (T08, T09) | `vcos-evaluator`, `vcos-evidence-auditor` | human approver |

## Knowledge required
- Kafka producer/consumer patterns in this repo [code: shared/events/producer.py] [code: services/entity/app/consumers/ingestion_consumer.py].
- Basic inferential statistics: point-biserial correlation, Fisher z confidence intervals, logistic regression sample-size rules of thumb.
- Approval models (`Decision`, `ReviewItem`) [doc: docs/GAP_ANALYSIS.md §D3]; eval service models [doc: docs/GAP_ANALYSIS.md §D9].

## Evaluation suite
| Suite | Pass |
|---|---|
| Event round-trip (approval → Kafka → eval) | record created with all fields |
| Append-only | update/delete rejected; correction linked |
| Statistics on fixed synthetic dataset | coefficients and CIs match reference values within 1e-6 |
| Minimum sample | n = 29 → insufficient data; n = 30 → statistic |
| Cross-tenant | tenant A's results identical with and without tenant B's data present |
| PII | no names/emails in `deal_outcome` (schema + data scan) |
| Regression | existing eval suite unchanged and passing |
