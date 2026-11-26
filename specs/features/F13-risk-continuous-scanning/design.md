# F13 Continuous Risk Scanning — Design

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G2 not yet approved

| Component | Design |
|---|---|
| Schedule | `risk_scan_schedule` (tenant_id, company_id, cadence) — RLS |
| Scheduler | periodic producer emitting scan jobs per tenant; consumer runs `risk_service` in tenant context (F01-NR-08) |
| Findings | fingerprint (type + normalised evidence hash) for dedup; `first_seen`, `last_confirmed_at`, `status` (open/dismissed) |
| Alerts | new finding → `PortfolioAlertEvent` [code: shared/events/schemas.py:43-49] |
| Budget | F19 budget check before each scan |

**Threats:** personal-data over-collection (NR-05), cross-tenant scan leakage (tenant context per job), alert fatigue (dedup, dismissal).

**Traceability:** NR-01 → T02, T03 · NR-02, 07 → T04 · NR-03 → T05 · NR-04, 05 → T06 · NR-06 → T07
