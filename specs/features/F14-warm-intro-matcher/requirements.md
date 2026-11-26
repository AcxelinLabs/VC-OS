# F14 Investor-Fit Suggestions — Requirements

**Status:** v0.2 (2026-11-23) · re-scoped by owner decision (no data exchange between tenants) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F14-PR-01 | Suggest best-fit VC firms; show firms that signalled interest in the category | [claimed: docs/CUSTOMER_PRESENTATION.md Slide 8 #10] | Not built. **"Signalled interest" withdrawn 2026-11-23** (cross-tenant data) | Slide 12; product principle 6 |
| F14-PR-02 | Matching model on top of the entity graph | Slide 12 | Not built; limited to platform reference data (no tenant graph) | — |
| F14-PR-03 | Launch plan: 1 warm-intro match | Slide 14 | Not built; **intro through VC-OS withdrawn** — founders contact investors themselves | — |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F14-NR-01 | THE SYSTEM SHALL compute investor-fit suggestions only from the founder's own startup-tenant data and platform reference data compiled from public sources, each field carrying its source and date. | Source-trace test: 100% of shown fields have a public source |
| F14-NR-02 | THE SYSTEM SHALL NOT read, use or display any data of a VC tenant (profiles, pipelines, scores, memos, decisions, interest, users) for suggestions. | Data-boundary test: 0 reads of VC-tenant tables or stores |
| F14-NR-03 | THE SYSTEM SHALL NOT tell any VC tenant that a founder viewed, saved or contacted it, and SHALL NOT route intro requests, materials or messages to investors. | Route inventory: no outbound path; event test |
| F14-NR-04 | WHEN showing suggestions, THE SYSTEM SHALL explain each one by the criteria that matched and their public sources. | Explanation coverage 100% |
| F14-NR-05 | *(withdrawn 2026-11-23: double-consent intro flow inside VC-OS)* The founder contacts investors outside VC-OS. | — |
| F14-NR-06 | Matching features SHALL NOT include protected personal attributes of founders. | Feature review in F21 risk register |
| F14-NR-07 | Suggestion runs SHALL count against plan entitlements (F06). | Quota test |
