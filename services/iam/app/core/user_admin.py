"""Tenant user management rules (specs F29-NR-04/05/06), on top of ``KeycloakAdmin``.

- Confinement: the target user's tenant is READ FROM KEYCLOAK and must equal the caller's tenant;
  otherwise the user is reported as not found (no existence oracle across tenants).
- Roles: tenant admins may assign only tenant roles — VC firm {admin, partner, analyst, viewer},
  startup workspace {admin, viewer}. Platform roles are never assignable here, and users holding a
  platform role are never managed through tenant endpoints.
- Last admin: a change that leaves the tenant without an enabled admin is refused.
- Audit: every action writes a content-free audit row (ids, role names, outcome — no names/e-mails).
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import write_audit_log
from app.core.keycloak_admin import KcUser, KeycloakAdmin, KeycloakAdminError
from shared.auth.jwt_policy import TenantClass, tenant_class_of
from shared.auth.platform import PLATFORM_ROLES

VC_ROLES = ("admin", "partner", "analyst", "viewer")
STARTUP_ROLES = ("admin", "viewer")


class UserNotFound(Exception):
    pass


class RuleViolation(Exception):
    """A request the rules refuse; ``code`` is shown to the admin."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


def allowed_roles(tenant_id: str) -> tuple[str, ...]:
    return STARTUP_ROLES if tenant_class_of(tenant_id) == TenantClass.STARTUP else VC_ROLES


def tenant_role(user: KcUser) -> str | None:
    """The user's tenant role (highest of the tenant roles they hold)."""
    for role in VC_ROLES:
        if role in user.roles:
            return role
    return None


@dataclass
class Actor:
    tenant_id: str
    sub: str


class UserAdmin:
    def __init__(self, kc: KeycloakAdmin, db: AsyncSession, actor: Actor) -> None:
        self.kc, self.db, self.actor = kc, db, actor

    async def _audit(self, action: str, resource_id: str | None, **meta) -> None:
        from shared.observability.metrics import ADMIN_ACTIONS_TOTAL

        ADMIN_ACTIONS_TOTAL.labels(action=action, outcome="ok").inc()
        await write_audit_log(self.db, self.actor.tenant_id, self.actor.sub, action, "user", resource_id,
                              metadata=meta)

    def _check_role(self, role: str) -> None:
        if role in PLATFORM_ROLES or role not in allowed_roles(self.actor.tenant_id):
            raise RuleViolation("ROLE_NOT_ALLOWED",
                                f"Allowed roles here: {', '.join(allowed_roles(self.actor.tenant_id))}.")

    async def list_users(self) -> list[KcUser]:
        users = await self.kc.list_users(self.actor.tenant_id)
        return [u for u in users if not (set(u.roles) & PLATFORM_ROLES)]

    async def _target(self, user_id: str) -> KcUser:
        try:
            user = await self.kc.get_user(user_id)
        except KeycloakAdminError as exc:
            if exc.status == 404:
                raise UserNotFound from None
            raise
        if user.tenant_id != self.actor.tenant_id or set(user.roles) & PLATFORM_ROLES:
            raise UserNotFound                      # another tenant's user looks exactly like a missing one
        return user

    async def _enabled_admins(self) -> list[KcUser]:
        return [u for u in await self.list_users() if u.enabled and "admin" in u.roles]

    async def _guard_last_admin(self, target: KcUser) -> None:
        if target.enabled and "admin" in target.roles and [u.id for u in await self._enabled_admins()] == [target.id]:
            raise RuleViolation("LAST_ADMIN", "This is the workspace's only active admin. Make someone else admin first.")

    async def create(self, *, email: str, first_name: str, last_name: str, role: str) -> tuple[KcUser, str]:
        self._check_role(role)
        user, password = await self.kc.create_user(tenant_id=self.actor.tenant_id, email=email,
                                                   first_name=first_name, last_name=last_name, role=role)
        await self._audit("user.create", user.id, role=role)
        return user, password

    async def change_role(self, user_id: str, role: str) -> KcUser:
        self._check_role(role)
        target = await self._target(user_id)
        if role != "admin":
            await self._guard_last_admin(target)
        await self.kc.set_realm_role(user_id, role, remove=list(VC_ROLES))
        await self._audit("user.role_change", user_id, role=role, previous=tenant_role(target))
        return await self.kc.get_user(user_id)

    async def set_enabled(self, user_id: str, enabled: bool) -> KcUser:
        target = await self._target(user_id)
        if user_id == self.actor.sub and not enabled:
            raise RuleViolation("SELF_DISABLE", "You cannot disable your own account.")
        if not enabled:
            await self._guard_last_admin(target)
        await self.kc.set_enabled(user_id, enabled)
        await self._audit("user.enable" if enabled else "user.disable", user_id)
        return await self.kc.get_user(user_id)

    async def remove(self, user_id: str) -> None:
        target = await self._target(user_id)
        if user_id == self.actor.sub:
            raise RuleViolation("SELF_REMOVE", "You cannot remove your own account.")
        await self._guard_last_admin(target)
        await self.kc.delete_user(user_id)
        await self._audit("user.remove", user_id)
