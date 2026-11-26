"""Shared Alembic environment for every VC-OS service (specs F01-T02).

Each service's ``alembic/env.py`` is just::

    from shared.db.alembic_env import run_migrations
    run_migrations("<service-name>")

Why shared: all 13 services use one Postgres database (``vcos``), so each service must
1. track its own revisions in its own version table (``alembic_version_<service>``)
   instead of colliding in the default ``alembic_version``; and
2. compare/autogenerate only its own tables — otherwise autogenerate in one service
   sees the other services' tables and proposes dropping them.

The database URL comes from ``MIGRATION_DATABASE_URL`` (owner role), else ``DATABASE_URL``
(asyncpg driver).
"""

from __future__ import annotations

import asyncio
import importlib
import os
import pkgutil

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from shared.models.base import Base

DEFAULT_URL = "postgresql+asyncpg://vcosadmin:changeme_dev@localhost:5432/vcos"


def import_service_models(package: str = "app.models") -> None:
    """Import every module in the service's models package so all tables register."""
    pkg = importlib.import_module(package)
    for module in pkgutil.iter_modules(pkg.__path__):
        importlib.import_module(f"{package}.{module.name}")


def database_url() -> str:
    # Migrations run as the table owner (vcos_owner, F01-T06) via MIGRATION_DATABASE_URL;
    # service roles (DATABASE_URL) have no DDL rights. DATABASE_URL stays as the fallback
    # for the throwaway verification DB (tools/db/verify_migrations.ps1).
    url = os.environ.get("MIGRATION_DATABASE_URL") or os.environ.get("DATABASE_URL", DEFAULT_URL)
    if url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]
    return url


def version_table_for(service: str) -> str:
    return "alembic_version_" + service.replace("-", "_")


def make_include_object(own_tables: set[str]):
    """Restrict Alembic's comparison to this service's tables (and their indexes etc.)."""

    def include_object(obj, name, type_, reflected, compare_to):
        if type_ == "table":
            return name in own_tables
        table = getattr(obj, "table", None)
        if table is not None:
            return table.name in own_tables
        return True

    return include_object


def run_migrations(service: str) -> None:
    import_service_models()
    metadata = Base.metadata
    options = dict(
        target_metadata=metadata,
        version_table=version_table_for(service),
        include_object=make_include_object(set(metadata.tables)),
        compare_type=True,
    )

    if context.is_offline_mode():
        context.configure(
            url=database_url(), literal_binds=True, dialect_opts={"paramstyle": "named"}, **options
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    def _run(connection) -> None:
        context.configure(connection=connection, **options)
        with context.begin_transaction():
            context.run_migrations()

    async def _main() -> None:
        config = context.config
        section = dict(config.get_section(config.config_ini_section, {}))
        section["sqlalchemy.url"] = database_url()
        engine = async_engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
        async with engine.connect() as connection:
            await connection.run_sync(_run)
        await engine.dispose()

    asyncio.run(_main())
