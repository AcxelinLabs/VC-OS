# F13 Continuous Risk Scanning — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F13-PR-01 | Continuous scanning | [claimed: docs/CUSTOMER_PRESENTATION.md Slide 4 #8] | Not implemented | [doc: docs/GAP_ANALYSIS.md §D8] |
| F13-PR-02 | Contract, compliance, cap-table, red-flag analysis | Slide 4 #8 | Implemented (one-shot) | §D8 |
| F13-PR-03 | Founder background check integrations | Slide 12 (2 weeks) | Not implemented; generic search only | §D8 |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F13-NR-01 | THE SYSTEM SHALL let each tenant set a re-scan cadence per company; scans SHALL run without a manual trigger in that tenant's context. | TC-GAP-D8-01 |
| F13-NR-02 | WHEN a re-scan finds an already-open finding, THE SYSTEM SHALL update `last_confirmed_at` instead of duplicating it. | TC-GAP-D8-02 |
| F13-NR-03 | WHEN a re-scan finds a new finding, THE SYSTEM SHALL create it and publish `vc.portfolio.alert`. | TC-GAP-D8-03 |
| F13-NR-04 | Each finding SHALL list its sources and dates. | Output test |
| F13-NR-05 | Founder adverse-media search SHALL use public sources only and SHALL NOT store more personal data than the finding needs. | Data review test |
| F13-NR-06 | Scheduled scans SHALL stop when the tenant's budget (F19) is exhausted, with a notice. | Budget test |
| F13-NR-07 | Users SHALL be able to dismiss a finding with a reason; dismissed findings do not re-alert unless evidence changes. | Dismissal test |
