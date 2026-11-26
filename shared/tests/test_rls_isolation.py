"""F01-T05: Postgres row-level security alone isolates tenants — on EVERY tenant table.

Catalog-driven: the tables come from the database (every table with ``tenant_id``), so a
new tenant table without RLS fails here. Rows for two tenants are seeded as superuser
(FK triggers off via ``session_replication_role = replica``); all checks then run as a
non-superuser probe role WITHOUT any application ``WHERE tenant_id`` filter — i.e. with
the application filter "patched out", proving the database is the backstop.

Needs a database migrated to every service's head (tools/db/verify_migrations.ps1
-KeepContainer) and VCOS_TEST_DATABASE_URL pointing at it as a superuser. Skipped otherwise.
"""

import os
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from shared.db.rls import UNPROTECTED_TENANT_TABLES_SQL
from shared.db.session import make_tenant_sessionmaker, tenant_session
from shared.testing_tenancy import CHECKED_COLUMN_VALUES

DB_URL = os.environ.get("VCOS_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")

PROBE_ROLE = "vcos_rls_probe"
PROBE_PASSWORD = "probe_test_only"  # test-only role in a throwaway container
EXPECTED_TENANT_TABLES = 45  # F04 +2 (2026-11-23); F06 +tenant_plans, quota_reservations, billing_events (2026-11-26)

TENANT_TABLES_SQL = text(
    "SELECT c.table_name FROM information_schema.columns c "
    "JOIN information_schema.tables t USING (table_schema, table_name) "
    "WHERE c.table_schema = 'public' AND c.column_name = 'tenant_id' AND t.table_type = 'BASE TABLE' "
    "ORDER BY 1"
)
REQUIRED_COLUMNS_SQL = text(
    "SELECT column_name, data_type, character_maximum_length FROM information_schema.columns "
    "WHERE table_schema = 'public' AND table_name = :t AND is_nullable = 'NO' "
    # checked columns are always set, even with a default (memos.kind depends on the tenant: F05)
    "AND (column_default IS NULL OR column_name = ANY(:checked)) ORDER BY ordinal_position"
)


def _value_sql(column: str, data_type: str, max_len: int | None, params: dict, key: str) -> str:
    """SQL expression (or bound parameter) for a NOT NULL column without a default."""
    if data_type == "uuid":
        return "gen_random_uuid()"
    if data_type in ("character varying", "text"):
        params[key] = uuid.uuid4().hex[: min(max_len or 12, 12)]
        return f":{key}"
    if data_type in ("integer", "bigint", "smallint", "numeric", "double precision", "real"):
        return "1"
    if data_type == "boolean":
        return "false"
    if data_type in ("json", "jsonb"):
        return "'{}'"
    if data_type.startswith("timestamp"):
        return "now()"
    if data_type == "date":
        return "current_date"
    raise AssertionError(f"no test value generator for {column} ({data_type})")


async def _seed_row(conn, table: str, tenant: str) -> None:
    checked = [c for (t, c) in CHECKED_COLUMN_VALUES if t == table]
    cols = (await conn.execute(REQUIRED_COLUMNS_SQL, {"t": table, "checked": checked})).all()
    names, values, params = [], [], {}
    for i, (col, dtype, max_len) in enumerate(cols):
        names.append(f'"{col}"')
        if col == "tenant_id":
            params["tenant"] = tenant
            values.append(":tenant")
        elif (table, col) in CHECKED_COLUMN_VALUES:          # columns with a CHECK constraint
            value = CHECKED_COLUMN_VALUES[(table, col)]
            params[f"p{i}"] = value(tenant) if callable(value) else value     # tenant-dependent (memos.kind)
            values.append(f":p{i}")
        else:
            values.append(_value_sql(col, dtype, max_len, params, f"p{i}"))
    await conn.execute(
        text(f'INSERT INTO "{table}" ({", ".join(names)}) VALUES ({", ".join(values)})'), params
    )


@pytest_asyncio.fixture
async def world():
    """Seed tenants A and B in every tenant table; yield (probe engine, tables, A, B)."""
    admin = create_async_engine(DB_URL)
    suffix = uuid.uuid4().hex[:8]
    tenant_a, tenant_b = f"rls-a-{suffix}", f"rls-b-{suffix}"
    async with admin.begin() as conn:
        tables = [r[0] for r in (await conn.execute(TENANT_TABLES_SQL)).all()]
        exists = (await conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": PROBE_ROLE})).first()
        if not exists:
            await conn.execute(text(
                f"CREATE ROLE {PROBE_ROLE} LOGIN PASSWORD '{PROBE_PASSWORD}' NOSUPERUSER NOBYPASSRLS"
            ))
        await conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {PROBE_ROLE}"))
        await conn.execute(text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {PROBE_ROLE}"))
        await conn.execute(text("SET LOCAL session_replication_role = replica"))
        for table in tables:
            for tenant in (tenant_a, tenant_b):
                await _seed_row(conn, table, tenant)
    probe = create_async_engine(
        make_url(DB_URL).set(username=PROBE_ROLE, password=PROBE_PASSWORD), pool_size=2
    )
    try:
        yield probe, tables, tenant_a, tenant_b, admin
    finally:
        await probe.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("SET LOCAL session_replication_role = replica"))
            for table in tables:
                await conn.execute(
                    text(f'DELETE FROM "{table}" WHERE tenant_id IN (:a, :b)'), {"a": tenant_a, "b": tenant_b}
                )
        await admin.dispose()


@pytest.mark.asyncio
async def test_catalog_every_tenant_table_is_protected(world):
    _, tables, *_rest, admin = world
    assert len(tables) == EXPECTED_TENANT_TABLES
    async with admin.connect() as conn:
        unprotected = [r[0] for r in (await conn.execute(text(UNPROTECTED_TENANT_TABLES_SQL))).all()]
    assert unprotected == []


@pytest.mark.asyncio
async def test_probe_role_cannot_bypass_rls(world):
    probe, *_ = world
    async with probe.connect() as conn:
        row = (await conn.execute(text(
            "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"
        ))).one()
    assert tuple(row) == (False, False)


@pytest.mark.asyncio
async def test_bound_tenant_sees_only_its_own_rows_in_every_table(world):
    probe, tables, tenant_a, tenant_b, _ = world
    problems = []
    async with tenant_session(tenant_a, make_tenant_sessionmaker(probe)) as s:
        for table in tables:
            # No application filter: RLS alone must hide everything that is not tenant A.
            rows = (await s.execute(text(f'SELECT tenant_id FROM "{table}"'))).scalars().all()
            if set(rows) != {tenant_a}:
                problems.append(f"{table}: saw {sorted(set(rows))}")
    assert problems == []


@pytest.mark.asyncio
async def test_unbound_session_sees_no_rows_in_any_table(world):
    probe, tables, *_ = world
    async with async_sessionmaker(probe)() as s:
        counts = {t: (await s.execute(text(f'SELECT count(*) FROM "{t}"'))).scalar() for t in tables}
    assert {t: c for t, c in counts.items() if c} == {}


@pytest.mark.asyncio
async def test_cannot_update_or_delete_other_tenants_rows(world):
    probe, tables, tenant_a, tenant_b, admin = world
    touched = {}
    async with tenant_session(tenant_a, make_tenant_sessionmaker(probe)) as s:
        for table in tables:
            upd = await s.execute(text(f'UPDATE "{table}" SET tenant_id = tenant_id WHERE tenant_id = :b'), {"b": tenant_b})
            dele = await s.execute(text(f'DELETE FROM "{table}" WHERE tenant_id = :b'), {"b": tenant_b})
            if upd.rowcount or dele.rowcount:
                touched[table] = (upd.rowcount, dele.rowcount)
    assert touched == {}
    async with admin.connect() as conn:  # B's rows are all still there
        for table in tables:
            n = (await conn.execute(text(f'SELECT count(*) FROM "{table}" WHERE tenant_id = :b'), {"b": tenant_b})).scalar()
            assert n == 1, table


@pytest.mark.asyncio
async def test_cannot_insert_a_row_for_another_tenant(world):
    probe, _tables, tenant_a, tenant_b, _ = world
    with pytest.raises(DBAPIError, match="row-level security"):
        async with tenant_session(tenant_a, make_tenant_sessionmaker(probe)) as s:
            await s.execute(
                text("INSERT INTO iam_audit_log (id, tenant_id, user_id, action, resource_type, created_at) "
                     "VALUES (gen_random_uuid(), :b, 'u', 'probe.insert', 'test', now())"),
                {"b": tenant_b},
            )


@pytest.mark.asyncio
async def test_cannot_move_own_row_to_another_tenant(world):
    probe, _tables, tenant_a, tenant_b, _ = world
    with pytest.raises(DBAPIError, match="row-level security"):
        async with tenant_session(tenant_a, make_tenant_sessionmaker(probe)) as s:
            await s.execute(text("UPDATE iam_audit_log SET tenant_id = :b WHERE tenant_id = :a"),
                            {"a": tenant_a, "b": tenant_b})


@pytest.mark.asyncio
async def test_empty_string_tenant_setting_matches_nothing(world):
    probe, tables, *_ = world
    async with probe.connect() as conn:
        await conn.execute(text("SELECT set_config('app.current_tenant', '', false)"))
        total = sum([(await conn.execute(text(f'SELECT count(*) FROM "{t}"'))).scalar() for t in tables])
    assert total == 0


@pytest.mark.asyncio
async def test_checked_columns_are_listed():
    """Every NOT NULL text column with a CHECK constraint has a seed value (CHECKED_COLUMN_VALUES),
    so the catalog-driven seeders here and in shared/testing_tenancy.py keep working."""
    engine = create_async_engine(DB_URL, hide_parameters=True)
    try:
        async with engine.connect() as conn:
            rows = (await conn.execute(text(
                "SELECT c.conrelid::regclass::text AS tbl, a.attname AS col FROM pg_constraint c "
                "JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey) "
                "WHERE c.contype = 'c' AND c.connamespace = 'public'::regnamespace AND a.attnotnull "
                "AND a.atttypid IN ('text'::regtype, 'varchar'::regtype)"))).all()
    finally:
        await engine.dispose()
    # tenant_id is always seeded with the tenant itself (it appears in ck_memos_kind_tenant, F05)
    checked = {(r.tbl, r.col) for r in rows if r.col != "tenant_id"}
    assert ("memos", "status") in checked
    assert checked <= set(CHECKED_COLUMN_VALUES), checked - set(CHECKED_COLUMN_VALUES)
