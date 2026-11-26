"""F01-T06: least-privilege database roles and the startup role check.

Static part (no database): the role map in shared/db/roles.py matches every service's
models, and every raw-SQL reference to another service's table is a declared cross read.

Database part (VCOS_TEST_DATABASE_URL = superuser URL of a DB migrated to every head):
provisions roles with test-only passwords, then checks attributes, the full privilege
matrix, DDL denial, and assert_unprivileged_db_role for both outcomes.
"""

import ast
import os
import pathlib
import re

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from shared.db.provision import provision
from shared.db.role_check import PrivilegedDatabaseRole, assert_unprivileged_db_role
from shared.db.roles import CROSS_SERVICE_READS, ERASER_ROLE, TENANT_SETTINGS_READERS, OWNER_ROLE, SERVICE_TABLES, service_role, table_owner_map

REPO = pathlib.Path(__file__).resolve().parents[2]
DB_URL = os.environ.get("VCOS_TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")

# Test-only credentials for a throwaway container.
OWNER_PW = "owner_test_only"
ERASER_PW = "eraser_test_only"
SVC_PW = {s: f"{s.replace('-', '_')}_test_only" for s in SERVICE_TABLES}
PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")


# ------------------------------------------------------------------ static
def _model_tables(service_dir: pathlib.Path) -> set[str]:
    tables = set()
    for f in (service_dir / "app" / "models").glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "__tablename__" for t in node.targets):
                tables.add(node.value.value)
    return tables


def test_role_map_matches_every_service_models():
    services = {p.name: _model_tables(p) for p in (REPO / "services").iterdir() if (p / "app" / "models").is_dir()}
    assert {s: set(t) for s, t in SERVICE_TABLES.items()} == services


def test_every_table_has_exactly_one_owner_service():
    owners = table_owner_map()
    assert len(owners) == sum(len(t) for t in SERVICE_TABLES.values()) == 45  # F04 +consent_records, startup_signup_attempts; F06 +tenant_plans, quota_reservations, billing_events


def test_cross_service_sql_is_declared():
    owners = table_owner_map()
    pattern = re.compile(r"(?i)\b(?:FROM|JOIN|INTO|UPDATE)\s+(" + "|".join(owners) + r")\b")
    found: dict[str, set[str]] = {}
    for f in (REPO / "services").glob("*/app/**/*.py"):
        service = f.relative_to(REPO / "services").parts[0]
        for table in pattern.findall(f.read_text(encoding="utf-8")):
            if owners[table] != service:
                found.setdefault(service, set()).add(table)
    assert found == {s: set(t) for s, t in CROSS_SERVICE_READS.items()}


# ------------------------------------------------------------------ database
@pytest_asyncio.fixture
async def admin():
    engine = create_async_engine(DB_URL, hide_parameters=True)
    async with engine.begin() as conn:
        await provision(conn, OWNER_PW, SVC_PW, ERASER_PW)
    yield engine
    await engine.dispose()


@needs_db
@pytest.mark.asyncio
async def test_eraser_role_has_only_select_and_delete_on_tenant_tables(admin):
    wrong = []
    async with admin.connect() as conn:
        attrs = (await conn.execute(text(
            "SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname = :r"),
            {"r": ERASER_ROLE})).one()
        assert tuple(attrs) == (False, False, False, False)
        for table in table_owner_map():
            for priv in PRIVILEGES:
                has = (await conn.execute(text("SELECT has_table_privilege(:r, :t, :p)"),
                                          {"r": ERASER_ROLE, "t": f"public.{table}", "p": priv})).scalar()
                if has != (priv in ("SELECT", "DELETE")):
                    wrong.append(f"{priv} {table}: {has}")
    assert wrong == []


def _engine_for(role: str, password: str):
    return create_async_engine(make_url(DB_URL).set(username=role, password=password), hide_parameters=True)


@needs_db
@pytest.mark.asyncio
async def test_roles_are_unprivileged(admin):
    roles = [OWNER_ROLE] + [service_role(s) for s in SERVICE_TABLES]
    async with admin.connect() as conn:
        rows = (await conn.execute(text(
            "SELECT rolname, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb, rolcanlogin "
            "FROM pg_roles WHERE rolname = ANY(:r)"), {"r": roles})).all()
    assert {r.rolname for r in rows} == set(roles)
    assert [r.rolname for r in rows if r.rolsuper or r.rolbypassrls or r.rolcreaterole or r.rolcreatedb] == []
    assert all(r.rolcanlogin for r in rows)


@needs_db
@pytest.mark.asyncio
async def test_privilege_matrix_is_exactly_own_tables_plus_declared_reads(admin):
    owners = table_owner_map()
    wrong = []
    async with admin.connect() as conn:
        for service in SERVICE_TABLES:
            role = service_role(service)
            for table, owner in owners.items():
                for priv in PRIVILEGES:
                    has = (await conn.execute(text("SELECT has_table_privilege(:r, :t, :p)"),
                                              {"r": role, "t": f"public.{table}", "p": priv})).scalar()
                    expected = (owner == service and priv in ("SELECT", "INSERT", "UPDATE", "DELETE")) or (
                        priv == "SELECT" and table in CROSS_SERVICE_READS.get(service, ())) or (
                        priv == "SELECT" and table == "tenant_settings" and service in TENANT_SETTINGS_READERS)
                    if has != expected:
                        wrong.append(f"{role} {priv} {table}: {has}")
    assert wrong == []


@needs_db
@pytest.mark.asyncio
async def test_all_tables_owned_by_owner_role(admin):
    async with admin.connect() as conn:
        others = (await conn.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tableowner <> :o"), {"o": OWNER_ROLE})).scalars().all()
    assert others == []


@needs_db
@pytest.mark.asyncio
async def test_service_role_cannot_run_ddl_or_read_foreign_tables(admin):
    engine = _engine_for("svc_portfolio", SVC_PW["portfolio"])
    try:
        for stmt in ("CREATE TABLE public.evil (id int)", "DROP TABLE public.watchlist_configs",
                     "ALTER TABLE public.watchlist_configs DISABLE ROW LEVEL SECURITY",
                     "SELECT 1 FROM public.raw_documents"):
            with pytest.raises(DBAPIError, match="permission denied|must be owner"):
                async with engine.begin() as conn:
                    await conn.execute(text(stmt))
    finally:
        await engine.dispose()


@needs_db
@pytest.mark.asyncio
async def test_startup_check_accepts_service_role_and_rejects_superuser(admin):
    svc = _engine_for("svc_portfolio", SVC_PW["portfolio"])
    try:
        assert await assert_unprivileged_db_role(svc) == "svc_portfolio"
    finally:
        await svc.dispose()
    with pytest.raises(PrivilegedDatabaseRole, match="SUPERUSER"):
        await assert_unprivileged_db_role(admin)


@needs_db
@pytest.mark.asyncio
async def test_provisioning_is_idempotent(admin):
    async with admin.begin() as conn:
        report = await provision(conn, OWNER_PW, SVC_PW)
    assert report.ownership_changed == [] and report.missing_tables == []
