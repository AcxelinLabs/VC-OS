# F08 Audit Trail and Notifications — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

| Component | Design |
|---|---|
| Decision linkage | `Decision.evidence_refs` (list of {type, id, version}) — migration with RLS; filled from the review item context |
| Append-only | DB grants: service role has INSERT/SELECT only on decisions |
| Events | approval producer using `shared/events/producer.py`; new `ApprovalDecidedEvent(BaseEvent)` (shared with F03-T02) |
| Notifier | replaces placeholder: consumer of approval + portfolio-alert topics → channel adapters (SMTP, Slack incoming webhook) → retry/backoff → dead-letter topic |
| Preferences | per-tenant channel config + per-user opt-in; content level (title+link / details) |

**Threats:** confidential deal data leaving to Slack/email (NR-07 default minimal), webhook misrouting across tenants (NR-08), tampering with history (NR-02).

**Traceability:** NR-01, 02 → T02 · NR-03 → T03 · NR-04 → T04 · NR-05–08 → T05, T06
