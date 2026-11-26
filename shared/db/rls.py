"""Row-level security for tenant tables (specs F01-T05, requirement F01-NR-02).

Every table with a ``tenant_id`` column gets RLS **enabled and forced** (forced so the
table owner is filtered too) and one policy for all commands:

    USING / WITH CHECK  tenant_id = NULLIF(current_setting('app.current_tenant', true), '')

``current_setting(..., true)`` returns NULL when the setting was never set in the session
and '' after a transaction-local value has ended; NULLIF turns both into NULL, and
``tenant_id = NULL`` is never true — an unbound session sees and writes nothing.

The value is set per transaction by ``shared.db.session.TenantSession`` (F01-T03).
Superusers and roles with BYPASSRLS ignore all of this, which is why services must
connect as non-superuser roles (F01-T06).

Alembic migrations import these helpers so the policy text is identical everywhere.
"""

from collections.abc import Iterable

POLICY_NAME = "tenant_isolation"
TENANT_PREDICATE = "tenant_id = NULLIF(current_setting('app.current_tenant', true), '')"


def _quote_ident(name: str) -> str:
    if not name.replace("_", "").isalnum():
        raise ValueError(f"unexpected table name: {name!r}")
    return f'"{name}"'


def enable_statements(table: str) -> list[str]:
    t = _quote_ident(table)
    return [
        f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY",
        f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY",
        f"DROP POLICY IF EXISTS {POLICY_NAME} ON {t}",
        f"CREATE POLICY {POLICY_NAME} ON {t} FOR ALL "
        f"USING ({TENANT_PREDICATE}) WITH CHECK ({TENANT_PREDICATE})",
    ]


def disable_statements(table: str) -> list[str]:
    t = _quote_ident(table)
    return [
        f"DROP POLICY IF EXISTS {POLICY_NAME} ON {t}",
        f"ALTER TABLE {t} NO FORCE ROW LEVEL SECURITY",
        f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY",
    ]


def enable_tenant_rls(op, tables: Iterable[str]) -> None:
    """Call from an Alembic ``upgrade()``."""
    for table in tables:
        for sql in enable_statements(table):
            op.execute(sql)


def disable_tenant_rls(op, tables: Iterable[str]) -> None:
    """Call from an Alembic ``downgrade()``."""
    for table in tables:
        for sql in disable_statements(table):
            op.execute(sql)


# Catalog query used by tests and tools/db/verify_migrations.ps1: tenant tables that are
# NOT fully protected (RLS off, not forced, or policy missing/different).
UNPROTECTED_TENANT_TABLES_SQL = f"""
SELECT c.relname
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = 'public'
WHERE c.relkind = 'r'
  AND EXISTS (SELECT 1 FROM pg_attribute a
              WHERE a.attrelid = c.oid AND a.attname = 'tenant_id' AND NOT a.attisdropped)
  AND NOT (
        c.relrowsecurity AND c.relforcerowsecurity
        AND EXISTS (SELECT 1 FROM pg_policies p
                    WHERE p.schemaname = 'public' AND p.tablename = c.relname
                      AND p.policyname = '{POLICY_NAME}' AND p.cmd = 'ALL'
                      AND p.qual LIKE '%app.current_tenant%'
                      AND p.with_check LIKE '%app.current_tenant%')
  )
ORDER BY 1
"""
