"""F01-T04 static check: no service API route takes the tenant-less ``get_db`` session.

Tenant tables must be read through ``get_tenant_db`` (or ``tenant_session`` when the
tenant comes from a validated token in the body). Fails on any regression.
"""

import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[2]
API_FILES = sorted(REPO.glob("services/*/app/api/*.py"))
UNBOUND = re.compile(r"Depends\(\s*get_db\s*\)|from shared\.db\.session import[^\n]*\bget_db\b")


def test_api_modules_exist():
    assert len(API_FILES) >= 13  # one or more router modules per service


def test_no_route_uses_unbound_get_db():
    offenders = [
        f"{path.relative_to(REPO)}:{n}"
        for path in API_FILES
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if UNBOUND.search(line)
    ]
    assert offenders == [], f"routes using tenant-less get_db: {offenders}"
