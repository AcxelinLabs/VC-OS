# F18 AWS Migration — Plan

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G3 not yet approved

| Step | Content | Tasks | Exit |
|---|---|---|---|
| 0 | Decisions (identity, agent hosting, model hosting, region, cost target) | T01 | recorded |
| 1 | IaC baseline (network, DB, identity, bus, storage) | T02 | apply + no drift |
| 2 | Tenancy + identity parity | T03, T04 | F01/F04 suites on AWS |
| 3 | Events, models, observability | T05–T07 | suites on AWS |
| 4 | Service-by-service cut-over | T08 | parity records |
| 5 | Cost measurement | T09 | report |

**Prerequisite:** F01, F02, F19, F20, F21 at G5 locally.
