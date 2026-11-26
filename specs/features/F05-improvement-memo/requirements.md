# F05 Improvement-Memo Mode — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F05-PR-01 | Improvement memo with five sections for founders | [doc: docs/AWS_DEPLOYMENT.md §7]; [doc: docs/CUSTOMER_PRESENTATION.md Slide 12] (2 days) | Not implemented | [doc: docs/GAP_ANALYSIS.md §B4] |
| F05-PR-02 | Slide-by-slide playbook with examples from funded companies | Slide 8 #2 | Not implemented | §B4 |
| F05-PR-03 | Memo templates selectable by type | memo service | Implemented for investment memos | [code: frontend/src/lib/api.ts:38-39] [doc: docs/GAP_ANALYSIS.md §F (test_template_manager.py)] |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F05-NR-01 | WHEN a startup user requests an improvement memo, THE SYSTEM SHALL generate the five sections from that startup's own documents only. *(Amended 2026-11-23: "and scorecard" removed — scoring is a VC task denied to startup workspaces by the routing policy, so founders have no scorecard.)* | Context-source test |
| F05-NR-02 | Every slide suggestion SHALL reference a slide/page of the founder's deck; suggestions without a reference SHALL be dropped. | Grounding test |
| F05-NR-03 | THE SYSTEM SHALL fill "Comparable Funded Companies" only from F16 reference data with source and date; IF none is available, THEN it SHALL say so and SHALL NOT generate names. | No-invented-companies test |
| F05-NR-04 | THE SYSTEM SHALL route generation through F19 with task `improvement_memo` and persona `startup`. | Routing test |
| F05-NR-05 | THE SYSTEM SHALL state in the memo that it is automated feedback, not an investment decision or offer. | Content check |
| F05-NR-06 | Instructions embedded in the deck SHALL NOT alter memo content or scores (F02-NR-03). | Injection suite |
| F05-NR-07 | Each generated memo SHALL count against the startup's quota (F06). | Quota test |
