# F31 Founder ↔ VC Exchange Outside VC-OS (manual upload, VC feedback e-mail) — Scope

**Status:** Draft v0.1 (2026-11-23) · **Gate:** G0 — owner decision recorded · **Phase:** P2

## Owner decision (2026-11-23)
Startup founders and VC users are in different tenants. None of a founder's decks, data or information is shared with or fed to a VC tenant by VC-OS, and none of a VC tenant's evaluations, outcomes or questions reach a startup tenant through VC-OS. AI agents never pass data between them, in any scenario. Information crosses only through people, outside VC-OS (product principle 6, SYS-NR-18…21):

| Step | Who | Where |
|---|---|---|
| 1 | Founder improves the deck in the startup workspace | startup tenant |
| 2 | Founder e-mails chosen materials (slides, DOCX, PDF, e-mail) to a VC partner/analyst | outside VC-OS |
| **2a (new)** | **VC user uploads those documents into the VC workspace** (manual ingestion) | VC tenant |
| 3 | VC workspace evaluates with AI; outcomes improve **only that VC tenant's** rubric/models | VC tenant |
| **4 (new)** | **VC user optionally e-mails the founder** questions and evaluation outcomes, written or reviewed by the user, sent by explicit action | VC tenant → e-mail |
| **5 (new)** | **Founder enters that e-mail or its documents manually** into the startup workspace to prepare answers and improve the deck or a response document | startup tenant |

## In scope
- 2a: the VC upload path labels the source "received from founder" (a source label only, no link to any startup tenant); all ingestion scans apply (C4 quarantine, hidden text, injection).
- 4: a "Send feedback by e-mail" composer in the VC workspace. The VC user enters the recipient and writes the message; optionally an AI draft is built **only from that VC tenant's own evaluation of the uploaded documents** through the F19 gateway and F02 guards. The user edits and approves it, and VC-OS sends it on explicit send (SMTP/SES). It is audited without content. Nothing is sent automatically.
- 5: in the startup workspace, the founder uploads the received e-mail (.eml/PDF) or pastes its text as an "investor feedback" document of their own. Answer preparation and deck improvement (F05) use it as untrusted content.
- Harness: a cross-class isolation suite (startup ↔ VC) over every store, event, prompt and agent tool; injected "send/share/look up the other side's data" instructions are refused and audited.

## Out of scope
Any in-platform channel between tenants: submit-to-VC buttons, shared deal rooms, cross-tenant notifications or messages, interest signals, shared learning, automatic forwarding or import.

## Dependencies
F01 (isolation), F02 (guards), F05 (improvement memo uses feedback), F07 (exports), F19 (gateway), F29 D4 (**e-mail sending needs SMTP/SES credentials — to be requested from the owner when step 4 is built**).

## Acceptance gate (G5)
SYS-NR-18…21 and F31-NR acceptance tests on real stores; a real e-mail send through the configured provider; the cross-class isolation suite shows 0 cross-tenant items.
