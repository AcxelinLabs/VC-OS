"""Set up the VC-OS database: roles → migrations (as vcos_owner) → grants → checks.

Specs F01-T06. Idempotent; used by ``make db-setup`` and the compose ``db-setup`` job.

Environment:
  VCOS_DB_ADMIN_URL          superuser URL (container init user), e.g.
                             postgresql+asyncpg://vcosadmin:...@postgres:5432/vcos
  VCOS_DB_OWNER_PASSWORD     password for vcos_owner (runs migrations, owns tables)
  VCOS_SVC_DB_PASSWORD       default password for every svc_<service> role
  VCOS_SVC_DB_PASSWORD_<SVC> optional per-service override (e.g. ..._MARKET_INTEL)
  VCOS_ERASER_DB_PASSWORD    password for vcos_eraser (tenant erasure, F01-T11); required

Exit code 0 only if every step and every final check passes. Never prints passwords.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))  # import shared/ without installing it

from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

from shared.db.provision import provision  # noqa: E402
from shared.db.rls import UNPROTECTED_TENANT_TABLES_SQL  # noqa: E402
from shared.db.roles import ERASER_ROLE, OWNER_ROLE, SERVICE_TABLES, password_env_var, service_role  # noqa: E402

MIGRATION_ORDER = list(SERVICE_TABLES)  # services are independent (no cross-service FKs)


def _require(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        sys.exit(f"setup_database: {name} is not set")
    return value


def _service_passwords() -> dict[str, str]:
    default = os.environ.get("VCOS_SVC_DB_PASSWORD", "")
    passwords = {s: os.environ.get(password_env_var(s), default) for s in SERVICE_TABLES}
    missing = [s for s, p in passwords.items() if not p]
    if missing:
        sys.exit(f"setup_database: no password for {missing} (set VCOS_SVC_DB_PASSWORD)")
    return passwords


async def _provision(admin_url: str, owner_pw: str, svc_pw: dict[str, str], eraser_pw: str, label: str) -> None:
    engine = create_async_engine(admin_url, hide_parameters=True)
    try:
        async with engine.begin() as conn:
            report = await provision(conn, owner_pw, svc_pw, eraser_pw)
    finally:
        await engine.dispose()
    print(f"[{label}] roles: {len(report.roles)}; ownership moved: {len(report.ownership_changed)}; "
          f"tables not created yet: {len(report.missing_tables)}")


def _migrate(owner_url: str) -> None:
    env = dict(os.environ, MIGRATION_DATABASE_URL=owner_url)
    for service in MIGRATION_ORDER:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=ROOT / "services" / service, env=env, capture_output=True, text=True,
        )
        if result.returncode != 0:
            print(result.stdout[-2000:], result.stderr[-4000:], sep="\n")
            sys.exit(f"setup_database: migration failed for {service}")
        print(f"[migrate] {service}: ok")


async def _final_checks(admin_url: str) -> None:
    engine = create_async_engine(admin_url, hide_parameters=True)
    problems: list[str] = []
    try:
        async with engine.connect() as conn:
            unprotected = [r[0] for r in (await conn.execute(text(UNPROTECTED_TENANT_TABLES_SQL))).all()]
            if unprotected:
                problems.append(f"tenant tables without forced RLS: {unprotected}")
            roles = [OWNER_ROLE, ERASER_ROLE] + [service_role(s) for s in SERVICE_TABLES]
            rows = (await conn.execute(
                text("SELECT rolname FROM pg_roles WHERE rolname = ANY(:r) AND (rolsuper OR rolbypassrls)"),
                {"r": roles},
            )).scalars().all()
            if rows:
                problems.append(f"privileged roles: {rows}")
            not_owned = (await conn.execute(text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tableowner <> :o"
            ), {"o": OWNER_ROLE})).scalars().all()
            if not_owned:
                problems.append(f"tables not owned by {OWNER_ROLE}: {list(not_owned)}")
    finally:
        await engine.dispose()
    if problems:
        sys.exit("setup_database: checks failed: " + "; ".join(problems))
    print("[check] RLS forced on all tenant tables; no privileged app roles; all tables owned by vcos_owner")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-migrate", action="store_true", help="only provision roles and grants")
    args = parser.parse_args()

    admin_url = _require("VCOS_DB_ADMIN_URL")
    owner_pw = _require("VCOS_DB_OWNER_PASSWORD")
    svc_pw = _service_passwords()
    eraser_pw = _require("VCOS_ERASER_DB_PASSWORD")
    owner_url = make_url(admin_url).set(username=OWNER_ROLE, password=owner_pw).render_as_string(hide_password=False)

    asyncio.run(_provision(admin_url, owner_pw, svc_pw, eraser_pw, "roles"))
    if not args.skip_migrate:
        _migrate(owner_url)
        asyncio.run(_provision(admin_url, owner_pw, svc_pw, eraser_pw, "grants"))
    asyncio.run(_final_checks(admin_url))


if __name__ == "__main__":
    main()
