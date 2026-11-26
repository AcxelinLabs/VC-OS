# F09 Agent Human Checkpoints — Plan

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G3 not yet approved

| Step | Content | Tasks | Exit |
|---|---|---|---|
| 0 | LangGraph vs bespoke path (follows F20 decision) | human | recorded |
| 1 | Verify workflow engine state handling | T01 | evidence |
| 2 | Policy config | T02 | tests |
| 3 | Pause/request, resume/reject | T03, T04 | TC-GAP-D5-01…03 |
| 4 | Timeouts; regression | T05, T06 | tests |

**Dependencies:** F20 (interrupts + checkpointer) or bespoke fallback; F08 (approval events).
