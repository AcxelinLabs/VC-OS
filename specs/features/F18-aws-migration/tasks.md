# F18 AWS Migration — Tasks

**Status:** Draft v0.1 (2026-11-15) · all **Not started**.

| ID | Task | Requirements | Tests / proof | Agent | Depends |
|---|---|---|---|---|---|
| F18-T01 | Decision records (identity, agent hosting, model hosting, region, cost target) | all | approved records | human | — |
| F18-T02 | IaC baseline per environment | NR-01 | apply + drift check | implementer | T01 |
| F18-T03 | Cloud DB with F01 roles and RLS | NR-02 | F01 suite on AWS | implementer | T02, F01 G5 |
| F18-T04 | Identity with persona/role claims | NR-03 | claim tests | implementer | T02, F04 G5 |
| F18-T05 | Event bus with tenant enforcement | NR-04 | event tests | implementer | T02 |
| F18-T06 | Bedrock / AWS-hosted model catalog entries | NR-05 | F19 suite | implementer | F19 G5 |
| F18-T07 | OTel export to AWS backends | NR-06 | F21 suites | implementer | F21 G5 |
| F18-T08 | Service-by-service cut-over with rollback | NR-07 | parity records | implementer | T03–T07 |
| F18-T09 | Measured cost report | NR-08 | report | evaluator | T08 |
