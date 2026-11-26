# F12 Market-Intel Signals — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F12-PR-01 | GitHub stars, HN discussions, LinkedIn signals | [claimed: docs/CUSTOMER_PRESENTATION.md Slide 4 #5] | Not implemented | [doc: docs/GAP_ANALYSIS.md §D7] |
| F12-PR-02 | Web search + LLM synthesis | Slide 4 #5 | Implemented (Tavily) | §D7 |
| F12-PR-03 | Market landscape / sizing | Slide 4 #5 | Heuristic only | §D7 |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F12-NR-01 | WHEN a company has a mapped GitHub organisation, THE SYSTEM SHALL include stars and recent commit activity with source URL and retrieval time. | TC-GAP-D7-01 |
| F12-NR-02 | WHEN relevant Hacker News threads exist, THE SYSTEM SHALL include links and counts, with retrieval time. | TC-GAP-D7-03 |
| F12-NR-03 | IF a signal source is unavailable, THEN THE SYSTEM SHALL mark that section unavailable and still complete the report. | TC-GAP-D7-02 |
| F12-NR-04 | THE SYSTEM SHALL label market size and saturation outputs "heuristic estimate" until a sourced dataset exists. | Output test |
| F12-NR-05 | Outbound queries reveal which companies a fund studies; THE SYSTEM SHALL NOT share query caches or results between tenants. | Cache isolation test |
| F12-NR-06 | Retrieved web content SHALL be treated as untrusted (F02). | Injection fixture test |
| F12-NR-07 | THE SYSTEM SHALL respect each source's rate limits and terms `[UNVERIFIED: terms of each API]`. | Rate-limit test; terms check in T01 |
