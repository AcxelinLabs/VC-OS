"""Idempotent role provisioning for the VC-OS database (specs F01-T06).

Runs as the Postgres superuser. Safe to run any number of times, before migrations
(creates roles and schema rights so ``vcos_owner`` can create tables) and after them
(ownership + per-service table grants). Passwords are passed to Postgres through
``format('%L')`` on the server — never interpolated in Python, never logged.

Callers MUST create their engine with ``hide_parameters=True``: SQLAlchemy otherwise
echoes bound parameters (the passwords) in error messages.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from shared.db.roles import (
    CROSS_SERVICE_READS,
    TENANT_SETTINGS_READERS,
    DML_PRIVILEGES,
    ERASER_PRIVILEGES,
    ERASER_ROLE,
    OWNER_ROLE,
    SERVICE_TABLES,
    service_role,
    table_owner_map,
)

ROLE_ATTRS = "LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION"


class UnmappedTables(RuntimeError):
    """Tables exist that no service owns in shared/db/roles.py — they would get no grants."""


@dataclass
class ProvisionReport:
    roles: list[str] = field(default_factory=list)
    ownership_changed: list[str] = field(default_factory=list)
    grants: dict[str, list[str]] = field(default_factory=dict)
    missing_tables: list[str] = field(default_factory=list)  # mapped but not created yet


async def _exec_formatted(conn: AsyncConnection, template: str, *args: str) -> None:
    """Build a utility statement with server-side format() (%I identifiers, %L literals)."""
    placeholders = ", ".join(f"CAST(:a{i} AS text)" for i in range(len(args)))
    stmt = (await conn.execute(
        text(f"SELECT format(CAST(:tpl AS text), {placeholders})"),
        {"tpl": template, **{f"a{i}": a for i, a in enumerate(args)}},
    )).scalar_one()
    await conn.execute(text(stmt))


async def _ensure_role(conn: AsyncConnection, role: str, password: str) -> None:
    if not password:
        raise ValueError(f"no password configured for role {role}")
    exists = (await conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role})).first()
    verb = "ALTER" if exists else "CREATE"
    await _exec_formatted(conn, f"{verb} ROLE %I WITH {ROLE_ATTRS} PASSWORD %L", role, password)


async def provision(
    conn: AsyncConnection,
    owner_password: str,
    service_passwords: dict[str, str],
    eraser_password: str = "",
) -> ProvisionReport:
    """Create/align roles, ownership and grants. ``conn`` must be a superuser connection.

    The eraser role is provisioned only when ``eraser_password`` is given.
    """
    report = ProvisionReport()
    owners = table_owner_map()

    await _ensure_role(conn, OWNER_ROLE, owner_password)
    report.roles.append(OWNER_ROLE)
    if eraser_password:
        await _ensure_role(conn, ERASER_ROLE, eraser_password)
        report.roles.append(ERASER_ROLE)
    for service in SERVICE_TABLES:
        role = service_role(service)
        await _ensure_role(conn, role, service_passwords.get(service, ""))
        report.roles.append(role)

    db_name = (await conn.execute(text("SELECT current_database()"))).scalar_one()
    for role in report.roles:
        await _exec_formatted(conn, "GRANT CONNECT ON DATABASE %I TO %I", db_name, role)
    await conn.execute(text("REVOKE CREATE ON SCHEMA public FROM PUBLIC"))
    await _exec_formatted(conn, "GRANT USAGE, CREATE ON SCHEMA public TO %I", OWNER_ROLE)

    tables = {
        r.tablename: r.tableowner
        for r in (await conn.execute(text(
            "SELECT tablename, tableowner FROM pg_tables WHERE schemaname = 'public'"
        ))).all()
    }
    unmapped = sorted(t for t in tables if t not in owners and not t.startswith("alembic_version_"))
    if unmapped:
        raise UnmappedTables(f"tables without an owning service in shared/db/roles.py: {unmapped}")

    for table, owner in sorted(tables.items()):
        if owner != OWNER_ROLE:
            await _exec_formatted(conn, "ALTER TABLE public.%I OWNER TO %I", table, OWNER_ROLE)
            report.ownership_changed.append(table)

    for service, own_tables in SERVICE_TABLES.items():
        role = service_role(service)
        await _exec_formatted(conn, "GRANT USAGE ON SCHEMA public TO %I", role)
        # Reset, then grant exactly what the map says (removes stale grants).
        await _exec_formatted(conn, "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM %I", role)
        await _exec_formatted(conn, "REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM %I", role)
        granted: list[str] = []
        for table in own_tables:
            if table in tables:
                await _exec_formatted(conn, f"GRANT {DML_PRIVILEGES} ON public.%I TO %I", table, role)
                granted.append(f"{table}:DML")
            else:
                report.missing_tables.append(table)
        for table in CROSS_SERVICE_READS.get(service, ()):
            if table in tables:
                await _exec_formatted(conn, "GRANT SELECT ON public.%I TO %I", table, role)
                granted.append(f"{table}:SELECT")
        if service in TENANT_SETTINGS_READERS and "tenant_settings" in tables:
            await _exec_formatted(conn, "GRANT SELECT ON public.%I TO %I", "tenant_settings", role)
            granted.append("tenant_settings:SELECT")
        await _exec_formatted(conn, "GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO %I", role)
        report.grants[role] = granted

    if eraser_password:
        await _exec_formatted(conn, "GRANT USAGE ON SCHEMA public TO %I", ERASER_ROLE)
        await _exec_formatted(conn, "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM %I", ERASER_ROLE)
        granted = []
        for table in sorted(owners):
            if table in tables:
                await _exec_formatted(conn, f"GRANT {ERASER_PRIVILEGES} ON public.%I TO %I", table, ERASER_ROLE)
                granted.append(f"{table}:SELECT,DELETE")
        report.grants[ERASER_ROLE] = granted
    return report
