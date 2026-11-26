# F01 Tenant Isolation — Skills and Evaluation

## Agents
| Step | Owner | Reviewers |
|---|---|---|
| Inventory (T01) | `vcos-evidence-auditor` (read-only scan) | `vcos-tenancy-guard` |
| Code tasks (T02–T12) | `vcos-implementer` | `vcos-evaluator` (tests), `vcos-tenancy-guard` (every diff) |
| Verification (T13) | `vcos-evaluator` | human approver |

## Knowledge required
- Postgres RLS semantics: `FORCE ROW LEVEL SECURITY`, owner vs. non-owner, `BYPASSRLS`, superuser bypass, `current_setting(name, missing_ok)`, `set_config(name, value, is_local)`.
- SQLAlchemy 2.x async sessions and the `after_begin` event; asyncpg connection pooling.
- python-jose `jwt.decode` audience handling; JWKS `kid` rotation.
- Repository facts: `shared/models/base.py`, `shared/db/session.py`, `shared/auth/middleware.py`, `shared/events/schemas.py`, `services/rag/app/core/embedder.py`.

## Evaluation suite (run at G4 for each task, all at G5)
| Suite | What it proves | Pass |
|---|---|---|
| Fail-closed tests | No tenant → no data | 100% |
| Layer-isolation (app filter patched out) | RLS alone isolates | 0 cross-tenant rows |
| TC-SEC-01…10 | Adversarial cross-tenant access | 10/10 |
| Concurrency (TC-SEC-09) | No context bleed | 0 mixed responses in 200+ interleaved requests |
| Role check | No superuser/BYPASSRLS | service refuses to start with a bad role |
| Static checks | no `get_db` for tenant tables; no formatted SQL with tenant values | 0 findings |
