# F31 Founder ↔ VC Exchange Outside VC-OS — Design

**Status:** Draft v0.1 (2026-11-23) · **Gate:** G2 pending (after G1)

## 1. Flow (who acts, where)
```
Startup tenant                              outside VC-OS                     VC tenant
founder improves deck ──► founder e-mails chosen files ──► VC user uploads them (manual)
                                                              │  ingestion scans, label "received from founder"
                                                              ▼
                                                           AI evaluation (own tenant only)
                                                              │  outcomes → this VC tenant's rubric only
                                                              ▼
founder uploads / pastes ◄── e-mail with questions/outcomes ◄── VC user writes/reviews, explicit Send
"investor feedback" doc      (sent by SMTP/SES on the user's action)
   │
   ▼
answer prep / deck improvement (F05, own tenant only)
```
There is no arrow between the two tenants inside VC-OS.

## 2. Components
| Component | Design |
|---|---|
| VC upload label | `source_label = "received_from_founder"` on the existing ingestion upload (F30-T14 path); free text only in the VC tenant; no startup-tenant id stored |
| Feedback composer | VC frontend page; optional AI draft through `shared/llm` (gateway task `feedback_draft`, F19) with context = the VC tenant's own evaluation of the uploaded documents (F02 guard, canary check); user edits; explicit Send |
| E-mail sender | IAM/notification service sender over SMTP/SES (credentials from the owner, F29 D4); audit `email_sent` (sender id, recipient domain, size; no content, no full address) |
| Founder feedback doc | startup-tenant upload/paste → ingestion with `doc_type = investor_feedback` (assignable, not reserved), all scans |
| Harness | cross-class isolation suite (F31-T01) + route/event/tool inventory: no endpoint, topic or agent tool takes a foreign tenant id or returns another tenant's data |

## 3. Threats → controls
| Threat | Control |
|---|---|
| Prompt asks the agent to "send the founder's deck to fund X" or "show what VC Y said" | refusal + audit (NR-08); agents have no cross-tenant tool |
| Injected instruction in an uploaded deck or e-mail | untrusted data (F02); scans at ingestion |
| AI draft leaks another tenant's data | context limited to same-tenant items; canary test |
| Automatic sending | send only on explicit user action (NR-04) |
| Feedback e-mail lands in VC-OS for the founder automatically | no inbound mail path; the founder uploads it (NR-06) |

**Traceability:** NR-01, NR-08 → T01 · NR-02 → T02 · NR-03…05 → T03 · NR-06 → T04 · NR-07 → T05
