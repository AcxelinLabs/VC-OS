# F26 Cross-Document Consistency — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F26-PR-01 | Highlight risks a human might miss, incl. unusual financial patterns | [doc: docs/CUSTOMER_PRESENTATION.md Slide 4 #8] | Partial — single-document analyzers | [doc: docs/GAP_ANALYSIS.md §D8] |
| F26-PR-02 | Every memo claim cites its source | Slide 4 #7 | Partial — citation builder exists | §D2 |
| F26-PR-03 | Competitor parity: contradiction detection | [claimed: https://venture-diligence.com/en/] | Not built in VC-OS | [doc: docs/VC-OS_Feature_Status_and_Competitor_Comparison.md §4] |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F26-NR-01 | WHEN a startup has two or more documents, THE SYSTEM SHALL extract comparable claims with document, page/slide and quoted span. | Extraction test on golden set |
| F26-NR-02 | THE SYSTEM SHALL normalise units and periods before comparing (e.g. monthly vs annual, thousands vs millions). | Normalisation tests |
| F26-NR-03 | WHEN two claims about the same metric and period differ beyond a tolerance, THE SYSTEM SHALL raise a consistency flag citing both sources. | Planted-contradiction recall/precision recorded |
| F26-NR-04 | Flags SHALL state the difference neutrally and SHALL NOT assert which document is correct. | Content test |
| F26-NR-05 | WHEN a new version of a document arrives, THE SYSTEM SHALL report material changes in claims versus the previous version. | Version-diff test |
| F26-NR-06 | Comparison SHALL use only the startup's own documents within the tenant. | Isolation test |
| F26-NR-07 | Extraction from documents SHALL be guarded by F02 (untrusted content). | Injection fixture |
