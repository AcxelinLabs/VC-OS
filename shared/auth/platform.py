"""The reserved platform (SaaS operator) tenant and its roles (specs F01-T11, F29 D1).

Platform roles count only for users of the platform tenant: a ``platform_admin`` role on a user of
any other tenant grants nothing.
"""

from __future__ import annotations

import os

PLATFORM_ADMIN = "platform_admin"        # registry read/write, platform cost (F29)
PLATFORM_VIEWER = "platform_viewer"      # registry + platform cost, read-only (F29)
PLATFORM_OPERATOR = "platform_operator"  # tenant erasure only (F01-T11)
PLATFORM_ROLES = frozenset({PLATFORM_ADMIN, PLATFORM_VIEWER, PLATFORM_OPERATOR})

# Tables owned by the platform tenant whose rows describe another tenant (column subject_tenant_id);
# tenant erasure deletes them too.
PLATFORM_SUBJECT_TABLES = ("billing_events", "platform_tenants", "platform_usage_records", "retention_schedules")


def platform_tenant_id() -> str:
    return os.getenv("PLATFORM_TENANT_ID", "vcos-platform")


def has_platform_role(user, *roles: str) -> bool:
    """True when ``user`` belongs to the platform tenant AND holds one of ``roles``."""
    return user.tenant_id == platform_tenant_id() and any(r in user.roles for r in roles)
