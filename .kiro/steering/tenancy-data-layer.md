---
inclusion: fileMatch
fileMatchPattern: "{services/**/models/**,services/**/alembic/**,shared/db/**,shared/models/**,shared/events/**}"
---

# Tenancy steering — loaded when editing data-layer files

Canonical content: #[[file:specs/features/F01-tenant-isolation/rules.md]]

- New tenant tables inherit `TenantAwareBase` (`shared/models/base.py`) and ship an RLS migration in the same change.
- Tenant id comes only from the verified token or the event envelope (`BaseEvent.tenant_id`).
- Parameterised SQL only — never format tenant values into SQL strings.
- Services must not connect as Postgres superuser or a `BYPASSRLS` role.
- Every change touching tenant data includes a two-tenant test.
- No table, column, event or consumer may link or move data between a startup tenant and a VC tenant (R-TEN-07, owner decision 2026-11-23). Founder materials enter a VC tenant only as a VC user's own upload, with no reference to the startup tenant.
