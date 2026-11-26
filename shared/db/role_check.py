"""Startup check: refuse to run as a privileged database role (specs F01-T06, F01-NR-04).

Postgres row-level security (F01-T05) is ignored for superusers and for roles with
BYPASSRLS. A service connected as such a role would silently lose tenant isolation, so
every service calls :func:`assert_unprivileged_db_role` in its lifespan and does not start.
There is deliberately no environment switch to disable this (break-glass access is an
open owner decision, F01 requirements §4).
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from shared.utils.logging import get_logger

logger = get_logger(__name__)

ROLE_QUERY = text(
    "SELECT current_user AS name, r.rolsuper AS superuser, r.rolbypassrls AS bypassrls "
    "FROM pg_roles r WHERE r.rolname = current_user"
)


class PrivilegedDatabaseRole(RuntimeError):
    """Raised when the service's database role could bypass row-level security."""


async def assert_unprivileged_db_role(bind: AsyncEngine | None = None) -> str:
    """Return the connected role name, or raise if it is a superuser / has BYPASSRLS."""
    if bind is None:
        from shared.db.session import engine as bind
    async with bind.connect() as conn:
        row = (await conn.execute(ROLE_QUERY)).one()
    if row.superuser or row.bypassrls:
        flags = [f for f, on in (("SUPERUSER", row.superuser), ("BYPASSRLS", row.bypassrls)) if on]
        message = (
            f"database role {row.name!r} has {' and '.join(flags)}; refusing to start because "
            "row-level security would not apply (F01-NR-04). Connect with the service's "
            "svc_<service> role — see tools/db/setup_database.py."
        )
        logger.error("db_role_rejected", role=row.name, flags=",".join(flags))
        raise PrivilegedDatabaseRole(message)
    logger.info("db_role_ok", role=row.name)
    return row.name
