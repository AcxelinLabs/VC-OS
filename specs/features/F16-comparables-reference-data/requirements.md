# F16 Comparables Reference Data — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F16-PR-01 | Comparable funded companies with decks and funding details | [claimed: docs/CUSTOMER_PRESENTATION.md Slide 8 #8] | Not built | Slide 12 |
| F16-PR-02 | ETL from Crunchbase/PitchBook/public filings | Slide 12 | Not built | — |
| F16-PR-03 | Public-deck corpus | Slide 12 | Not built | — |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F16-NR-01 | THE SYSTEM SHALL store reference data in a dedicated area that tenant roles can read but not write. | Write attempt by tenant role fails |
| F16-NR-02 | Every reference record SHALL carry source, licence, retrieved_at and record version. | Provenance completeness 100% |
| F16-NR-03 | THE SYSTEM SHALL load data only from sources whose licence permits this use, recorded in a decision. | Loader rejects unlisted sources |
| F16-NR-04 | Reference data SHALL contain no record derived from any tenant's data. | Lineage check |
| F16-NR-05 | Personal data in reference records SHALL be limited to public business facts (e.g. founder name and role as published); no contact details. | Schema review |
| F16-NR-06 | THE SYSTEM SHALL support correction and takedown requests with an audit trail. | Process test |
| F16-NR-07 | Consumers (F05, F10, F14) SHALL show source and as-of date with any reference fact. | Consumer tests |
