# F18 AWS Migration — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F18-PR-01 | Lambda for ~10 services, Fargate Spot for 3, Step Functions for agents | [doc: docs/AWS_DEPLOYMENT.md §2–3] | Not implemented | [doc: docs/GAP_ANALYSIS.md §A4] |
| F18-PR-02 | Aurora Serverless v2, schema per service, pgvector, RLS | AWS_DEPLOYMENT §4–5 | Not implemented | §A7, §A11 |
| F18-PR-03 | Two Cognito pools | AWS_DEPLOYMENT §6 | Not implemented | §A5 |
| F18-PR-04 | EventBridge replaces Kafka | AWS_DEPLOYMENT §8 | Not implemented | §A6 |
| F18-PR-05 | Bedrock replaces Anthropic API + Ollama | AWS_DEPLOYMENT §9 | Not implemented | §A9 |
| F18-PR-06 | Terraform module layout | AWS_DEPLOYMENT §14 | Not implemented; directory absent | §A1 |
| F18-PR-07 | 7-week migration plan | AWS_DEPLOYMENT §15 | Not started | §A |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F18-NR-01 | THE SYSTEM SHALL define all AWS resources in version-controlled IaC with per-environment state. | `plan` shows no drift after apply |
| F18-NR-02 | THE SYSTEM SHALL apply the same RLS policies and non-superuser roles as F01 in the cloud database. | F01 layer-isolation suite passes on AWS |
| F18-NR-03 | Identity in AWS SHALL issue the same `tenant_id`, `tenant_class` and role claims that F01/F04/F19 rely on. | Token claim tests |
| F18-NR-04 | Every cloud event SHALL carry `tenant_id`, and consumers SHALL enforce it as in F01-NR-08. | Event tests |
| F18-NR-05 | Bedrock and any AWS-hosted open-source models SHALL be added as F19 catalog entries; routing policy SHALL remain the single source of model choice. | F19 policy suite passes on AWS |
| F18-NR-06 | THE SYSTEM SHALL export OTel traces/metrics to the chosen AWS backends with the F21 span schema and tenant safety. | F21 suites pass |
| F18-NR-07 | THE SYSTEM SHALL cut over service by service with parity tests and rollback to the local/previous environment. | Parity records per service |
| F18-NR-08 | THE SYSTEM SHALL record measured monthly cost per environment and compare with the projections. | Cost report |
