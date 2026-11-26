# F21 AI Governance, Observability, LLMOps and MLOps — Scope

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G0 not yet approved · **Phase:** P0 (observability) / P1 (rest)

## Problem
- **Observability:** every service sets up an OpenTelemetry tracer exporting to the collector [code: shared/utils/tracing.py:12-25], and the compose file provides OTel Collector, Prometheus, Grafana and Loki (`observability` profile) and Langfuse (`llm-tracing` profile) [code: docker-compose.infra.yml]. No code sends anything to Langfuse, and no LLM-specific spans (model, tokens, cost, decisions) exist [code: grep 2026-11-14].
- **LLMOps:** prompts are inline in service code; there is no prompt registry, prompt versioning, or evaluation gate on prompt/model changes. The eval service provides RAG-quality scoring and cost tracking that can be built on [doc: docs/GAP_ANALYSIS.md §D9].
- **MLOps:** no experiment tracking or model registry for the statistical/ML components that F03, F10 and F14 introduce [code: grep 2026-11-14 — no MLflow].
- **Governance:** no inventory of agents, models, prompts and tools; no policy-as-code; no AI risk register; customer materials make AI and security claims without an evidence process [doc: docs/VC-OS_Feature_Status_and_Competitor_Comparison.md §3.2].

## In scope
1. LLM/agent observability: spans for model calls, routing decisions (F19), guard decisions (F02), agent nodes (F20); tenant-tagged, content-free by default; dashboards and alerts.
2. LLMOps: prompt registry + versioning, evaluation-in-CI, staged rollout, production quality monitoring, rollback.
3. MLOps: experiment tracking, model registry, model cards, data lineage, drift monitoring for non-LLM models.
4. Governance: AI inventory, policy-as-code ownership (F19 routing, F02 guards), change control, human-oversight map, AI incident process, risk register mapped to a recognised framework.
5. Tool selection for each area (decision records).

## Out of scope
Claiming certification or regulatory compliance (no audit has occurred); AWS-native equivalents (F18).

## Acceptance gate (G5)
Trace coverage test passes; prompt/model change without eval evidence is blocked in CI; inventory generated and complete; risk register reviewed by the owner.
