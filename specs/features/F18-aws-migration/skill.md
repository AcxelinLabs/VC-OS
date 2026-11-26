# F18 AWS Migration — Skills and Evaluation

**Agents:** architect (decisions, design), implementer (IaC, adapters), evaluator (suites on AWS), tenancy-guard (IAM, data stores), evidence-auditor (cost and status claims).
**Knowledge:** `docs/AWS_DEPLOYMENT.md`; Terraform or CDK (decision); Aurora RLS; identity provider claims; Bedrock; OTel exporters.

| Suite | Pass |
|---|---|
| F01 isolation suite on AWS stores | 100% |
| F02 adversarial suite on AWS | thresholds met |
| F19 policy suite with Bedrock entries | 100% |
| F20 parity on AWS hosting | identical |
| F21 trace coverage/tenancy | 100% |
| IaC drift | none |
