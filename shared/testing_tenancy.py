"""Test helper (F01): real-Postgres tenancy tests run as a service's least-privilege role.

Requires VCOS_TEST_DATABASE_URL (superuser URL of a throwaway DB migrated to every head).
Passwords below are test-only and valid only in that throwaway database. No runtime use.
"""

from __future__ import annotations

import os
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from shared.auth.jwt_policy import CurrentUser
from shared.auth.middleware import get_current_user
from shared.db.provision import provision
from shared.db.roles import SERVICE_TABLES, service_role
from shared.db.session import get_tenant_db, make_tenant_sessionmaker, tenant_session

DB_URL = os.environ.get("VCOS_TEST_DATABASE_URL")
OWNER_PW = "owner_test_only"
ERASER_PW = "eraser_test_only"
SVC_PW = {s: f"{s.replace('-', '_')}_test_only" for s in SERVICE_TABLES}


async def provisioned_admin() -> AsyncEngine:
    """Superuser engine after (idempotent) role provisioning."""
    admin = create_async_engine(DB_URL, hide_parameters=True)
    async with admin.begin() as conn:
        await provision(conn, OWNER_PW, SVC_PW, ERASER_PW)
    return admin


def eraser_engine(**kwargs) -> AsyncEngine:
    from shared.db.roles import ERASER_ROLE

    return create_async_engine(make_url(DB_URL).set(username=ERASER_ROLE, password=ERASER_PW),
                               hide_parameters=True, **kwargs)


_COLUMNS_SQL = (
    "SELECT column_name, data_type, character_maximum_length, is_nullable = 'YES' AS nullable "
    "FROM information_schema.columns WHERE table_schema = 'public' AND table_name = :t "
    # columns with a default are left to it — except checked ones whose right value depends on the tenant
    # (memos.kind: the default 'investment' is refused in a startup workspace, ck_memos_kind_tenant)
    "AND (column_default IS NULL OR column_name = ANY(:checked)) ORDER BY ordinal_position"
)
_FKS_SQL = (
    "SELECT c.conrelid::regclass::text AS child, a.attname AS col, c.confrelid::regclass::text AS parent "
    "FROM pg_constraint c JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey) "
    "WHERE c.contype = 'f' AND c.connamespace = 'public'::regnamespace"
)


# Seed values for NOT NULL columns that have a CHECK constraint (random text would be refused).
# A test (test_checked_columns_are_listed) fails when a new CHECK on a text column is not listed.
CHECKED_COLUMN_VALUES: dict[tuple[str, str], object] = {
    ("memos", "status"): "draft",        # F07 lifecycle (ck_memos_status)
    # F05 (ck_memos_kind_tenant): improvement memos only in startup workspaces, investment memos elsewhere
    ("memos", "kind"): lambda tenant: "improvement" if tenant.startswith("startup-sandbox:") else "investment",
    # F06 (ck_tenant_plans_status, ck_quota_reservations_status)
    ("tenant_plans", "status"): "active",
    ("quota_reservations", "status"): "pending",
}


async def seed_every_tenant_table(conn, tenant: str) -> dict[str, str]:
    """Insert one row per tenant table for ``tenant`` with REAL foreign-key links to that
    tenant's parent rows (constraints enforced). Returns {table: row id}."""
    import uuid as _uuid

    from sqlalchemy import text as _text

    from shared.db.roles import table_owner_map

    fks = [(r.child, r.col, r.parent) for r in (await conn.execute(_text(_FKS_SQL))).all()]
    tables = sorted(table_owner_map())
    ids: dict[str, str] = {}
    pending = list(tables)
    while pending:
        progressed = False
        for table in list(pending):
            parents = {p for c, _, p in fks if c == table and p != table}
            if not parents <= set(ids):
                continue
            checked = [c for (t, c) in CHECKED_COLUMN_VALUES if t == table]
            cols = (await conn.execute(_text(_COLUMNS_SQL), {"t": table, "checked": checked})).all()
            fk_cols = {col: parent for c, col, parent in fks if c == table and parent != table}
            names, values, params = [], [], {}
            for i, (col, dtype, max_len, nullable) in enumerate(cols):
                key = f"p{i}"
                if col == "id":
                    ids[table] = str(_uuid.uuid4())
                    params[key] = ids[table]
                elif col == "tenant_id":
                    params[key] = tenant
                elif col in fk_cols:
                    params[key] = ids[fk_cols[col]]
                elif (table, col) in CHECKED_COLUMN_VALUES:
                    value = CHECKED_COLUMN_VALUES[(table, col)]
                    params[key] = value(tenant) if callable(value) else value
                elif nullable:
                    continue
                elif dtype == "uuid":
                    params[key] = str(_uuid.uuid4())
                elif dtype in ("character varying", "text"):
                    params[key] = _uuid.uuid4().hex[: min(max_len or 12, 12)]
                elif dtype in ("integer", "bigint", "smallint", "numeric", "double precision", "real"):
                    params[key] = 1
                elif dtype == "boolean":
                    params[key] = False
                elif dtype in ("json", "jsonb"):
                    params[key] = "{}"
                elif dtype.startswith("timestamp") or dtype == "date":
                    names.append(f'"{col}"')
                    values.append("now()")
                    continue
                else:
                    raise AssertionError(f"no seed value for {table}.{col} ({dtype})")
                names.append(f'"{col}"')
                cast = "uuid" if dtype == "uuid" else "json" if dtype in ("json", "jsonb") else ""
                values.append(f"CAST(:{key} AS {cast})" if cast else f":{key}")
            await conn.execute(_text(f'INSERT INTO "{table}" ({", ".join(names)}) VALUES ({", ".join(values)})'),
                               params)
            pending.remove(table)
            progressed = True
        if not progressed:
            raise AssertionError(f"cannot order seeding for {pending}")
    return ids


def service_engine(service: str, **kwargs) -> AsyncEngine:
    url = make_url(DB_URL).set(username=service_role(service), password=SVC_PW[service])
    return create_async_engine(url, hide_parameters=True, **kwargs)


def user_for(tenant: str, roles: list[str] | None = None) -> CurrentUser:
    return CurrentUser(sub=f"user-{tenant}", tenant_id=tenant, email="u@example.com",
                       roles=roles or ["admin", "partner", "analyst"], name="u")


def bind_app(app: FastAPI, engine: AsyncEngine) -> None:
    """Auth from header ``x-test-tenant`` (stands in for the verified JWT); DB sessions bound
    to that tenant on the service-role engine — the production ``get_tenant_db`` path."""
    factory = make_tenant_sessionmaker(engine)

    async def _user(request: Request) -> CurrentUser:
        return user_for(request.headers["x-test-tenant"])

    async def _db(user: Annotated[CurrentUser, Depends(get_current_user)]):
        async with tenant_session(user.tenant_id, factory) as session:
            yield session

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_tenant_db] = _db
