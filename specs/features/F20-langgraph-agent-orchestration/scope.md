# F20 Agent Orchestration on LangGraph / LangChain — Scope

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G0 not yet approved · **Phase:** P1

## Problem
`services/agent-runtime` runs four workflows (`startup_intake`, `full_diligence`, `portfolio_health`, `market_scan`) on a bespoke async engine that calls sibling services over HTTP, records execution traces, and cannot pause for a human [doc: docs/GAP_ANALYSIS.md §A10, §D5]. A Temporal container is provisioned but unused, and the AWS plan proposes Step Functions [doc: docs/AWS_DEPLOYMENT.md §13.6]. There is no LangChain or LangGraph code in the repo [code: grep 2026-11-14]. Planned startup-facing agents (deck coach, improvement memo, practice interviewer) have no runtime at all.

## Goal
Run every VC-OS agent workflow as a LangGraph state graph in which each run carries its tenant, persona and permissions; every model call goes through the F19 gateway; every tool call is allow-listed and uses the caller's token; every step is guarded (F02), evaluated and traced (F21); human checkpoints use graph interrupts with durable checkpoints (F09).

## In scope
1. LangGraph `StateGraph` versions of the four existing workflows, proven at parity with the current engine.
2. Multi-agent pattern: a supervisor graph routing to specialist sub-graphs — VC persona: screening, financial, market, risk, memo agents; startup persona: deck-coach, improvement-memo (F05), practice-interviewer (F15) agents.
3. LangChain tools wrapping sibling-service HTTP endpoints, with per-agent allow-lists and caller-token forwarding.
4. Durable checkpointing in Postgres, scoped by tenant (RLS, F01), enabling pause/resume (F09) and audit replay.
5. Per-run limits: max steps, wall-clock timeout, cost budget (F19).
6. Feature-flagged cut-over from the bespoke engine; decision on the unused Temporal container.

## Out of scope
LangGraph Platform / LangSmith hosted products (`[DECISION NEEDED]` if wanted — F21); Step Functions (F18); new business workflows beyond those listed.

## Tenant boundary
Graph state, checkpoints and run history are C2 data of the run's tenant. A run's tenant/persona cannot change after start.

## Acceptance gate (G5)
Parity tests for the four workflows; tool-scope, tenant and persona tests; interrupt/resume test; traces present for every step.
