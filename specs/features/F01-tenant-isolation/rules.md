# F01 Tenant Isolation — Feature Rules

Adds to `specs/system/rules.md`; never relaxes it.

- **F01-R-01** No service code may import `get_db` for tenant tables once F01-T04 lands; CI greps for it.
- **F01-R-02** Every Alembic migration that creates a table with `tenant_id` must enable + force RLS in the same revision; CI checks the catalog after `alembic upgrade head`.
- **F01-R-03** `set_config` is always called with a bound parameter; string formatting of tenant values in SQL is a Blocker.
- **F01-R-04** Application-level `tenant_id` filters stay in place after RLS (defense in depth); removing one requires a tenancy-guard review.
- **F01-R-05** Tests use at least two synthetic tenants (`tenant-a`, `tenant-b`) and, after F04, one `startup-sandbox:test`.
- **F01-R-06** No role used by a running service may be granted `BYPASSRLS` or `SUPERUSER`.
- **F01-R-07** Any break-glass/operator path is out of scope until `[DECISION NEEDED]` in requirements §3 is resolved.
