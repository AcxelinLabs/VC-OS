# F09 Agent Human Checkpoints — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F09-PR-01 | Human checkpoints where you want them | [doc: docs/CUSTOMER_PRESENTATION.md Slide 4 #11] | Not implemented | [doc: docs/GAP_ANALYSIS.md §D5] |
| F09-PR-02 | Human approval as wait-for-callback task | [doc: docs/AWS_DEPLOYMENT.md §13.6] | Not implemented (target) | — |
| F09-PR-03 | Approval-requested event for checkpoints | `shared/events` | Schema exists, no producer | [code: shared/events/schemas.py:52-59] |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F09-NR-01 | THE SYSTEM SHALL define, per workflow type, which steps require approval and which role may approve, in versioned config. | Config tests |
| F09-NR-02 | WHEN a run reaches a checkpoint, or a guard/routing decision requires approval, THE SYSTEM SHALL pause, persist state, and create an approval review item. | TC-GAP-D5-01 |
| F09-NR-03 | WHEN an authorised user approves, THE SYSTEM SHALL resume from the next step without re-executing completed steps. | TC-GAP-D5-02 |
| F09-NR-04 | WHEN rejected, THE SYSTEM SHALL terminate the run and publish completion with outcome `rejected`. | TC-GAP-D5-03 |
| F09-NR-05 | IF no decision arrives within the configured timeout, THEN THE SYSTEM SHALL escalate to the next role and, after a second timeout, terminate. | Timeout test |
| F09-NR-06 | Workflows without checkpoints SHALL behave as today. | TC-GAP-D5-04 |
| F09-NR-07 | Only users of the run's tenant with the required role SHALL resume a run. | Cross-tenant + role tests |
