# F18 AWS Migration — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

Baseline: `docs/AWS_DEPLOYMENT.md` §2–§14, adjusted by later specs:

| AWS_DEPLOYMENT element | Adjustment from later specs |
|---|---|
| Step Functions for agents (§13.6) | LangGraph graphs (F20) hosted on ECS/Lambda, unless decided otherwise; Step Functions remains an option |
| Bedrock task map (§13.3) | becomes catalog entries behind F19 routing policy; no hard-coded map |
| RLS via `SET LOCAL` f-string example (§5) | replaced by parameterised `set_config` (F01-R-03) |
| CloudWatch/X-Ray only (§11) | OTel export with F21 span schema; Langfuse/Phoenix decision applies |
| Cognito two pools (§6) | must reproduce F04 persona claims; Keycloak-on-AWS is an alternative |
| `pgvector` (§4) | requires a re-index plan from Qdrant (F19-NR-12) — vectors are model- and store-specific |

Threats carried over: tenant isolation per store (F01), guard placement (F02), key handling (F19), trace tenancy (F21), plus cloud-specific IAM least privilege and S3 prefix isolation.

Traceability: NR-01 → T02 · NR-02 → T03 · NR-03 → T04 · NR-04 → T05 · NR-05 → T06 · NR-06 → T07 · NR-07 → T08 · NR-08 → T09
