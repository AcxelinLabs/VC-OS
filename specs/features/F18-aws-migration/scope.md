# F18 AWS Migration — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P5

## Problem
`docs/AWS_DEPLOYMENT.md` describes a target AWS architecture (Lambda/Fargate, Aurora + pgvector + RLS, Cognito, EventBridge, Neptune, Bedrock, Step Functions, Terraform); none of it exists in code, and `infrastructure/terraform/` does not exist [doc: docs/GAP_ANALYSIS.md §A]. The recommended sequencing is to migrate only after tenancy and guardrails exist, so they are designed once [doc: docs/SOLUTION_ARCHITECTURE.md §4].

## In scope
Infrastructure as code; data stores with the same tenancy model as F01; identity mapping preserving persona/role claims; event bus with `tenant_id` in every event; model providers added to the F19 catalog (Bedrock for licensed models; a self-hosted option for open-source models); agent runtime hosting for F20 graphs; observability export for F21; staged cut-over with parity tests.

## Out of scope
Multi-region active-active; Silo tenancy (separate spec when needed).

## Decisions needed
`[DECISION NEEDED]` Cognito vs. keeping Keycloak; LangGraph on ECS/Lambda vs. Step Functions; open-source model hosting on AWS; region and data residency; cost targets (the estimates in AWS_DEPLOYMENT §12 are projections, not measurements).

## Acceptance gate (G5)
All P0–P4 suites pass against the AWS environment; tenant isolation suite passes per store; measured cost recorded.
