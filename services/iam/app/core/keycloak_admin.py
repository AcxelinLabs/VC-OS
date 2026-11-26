"""Keycloak Admin REST client for tenant user management (specs F29-NR-02/04, decision D2).

Client-credentials token of the confidential client ``vcos-iam-admin`` (service account with
realm-management view-users / query-users / manage-users / view-realm). The service account can
touch ANY user of the realm, so tenant confinement is enforced by the caller
(``app/core/user_admin.py``): every user returned here carries the tenant read from Keycloak.

Configuration: ``KEYCLOAK_URL``, ``KEYCLOAK_REALM`` (default vc-os), ``KEYCLOAK_ADMIN_CLIENT_ID``
(default vcos-iam-admin), ``KEYCLOAK_ADMIN_CLIENT_SECRET`` (``.env`` only; a missing secret is an
error that asks the owner, rule R-EV-07). Nothing here logs user names, e-mails or passwords.
"""

from __future__ import annotations

import os
import secrets
import string
import time
from dataclasses import dataclass, field

import httpx

from shared.utils.logging import get_logger

logger = get_logger(__name__)


class KeycloakAdminError(RuntimeError):
    def __init__(self, op: str, status: int | None, detail: str = "") -> None:
        super().__init__(f"keycloak admin {op} failed ({status})")
        self.op, self.status, self.detail = op, status, detail


class KeycloakConflict(KeycloakAdminError):
    """409 from Keycloak, e.g. a user with this e-mail already exists."""


@dataclass
class KcUser:
    id: str
    username: str
    email: str | None
    first_name: str | None
    last_name: str | None
    enabled: bool
    tenant_id: str | None
    roles: list[str] = field(default_factory=list)
    created_ms: int | None = None


def temporary_password(length: int = 16) -> str:
    """Server-generated temporary password (letters, digits, symbols); shown once, never logged."""
    alphabet = string.ascii_letters + string.digits + "!@#%^*-_"
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.islower() for c in pw) and any(c.isupper() for c in pw) and any(c.isdigit() for c in pw)
                and any(not c.isalnum() for c in pw)):
            return pw


class KeycloakAdmin:
    def __init__(self, base_url: str | None = None, realm: str | None = None, client_id: str | None = None,
                 client_secret: str | None = None, *, http: httpx.AsyncClient | None = None,
                 timeout: float = 15.0) -> None:
        self.base = (base_url or os.getenv("KEYCLOAK_URL", "http://keycloak:8080")).rstrip("/")
        self.realm = realm or os.getenv("KEYCLOAK_REALM", "vc-os")
        self.client_id = client_id or os.getenv("KEYCLOAK_ADMIN_CLIENT_ID", "vcos-iam-admin")
        self._secret = client_secret if client_secret is not None else os.getenv("KEYCLOAK_ADMIN_CLIENT_SECRET", "")
        self._http = http
        self._timeout = timeout
        self._token: str | None = None
        self._token_expires = 0.0

    # ------------------------------------------------------------------ plumbing
    def _client(self) -> httpx.AsyncClient:
        if self._http is None:
            self._http = httpx.AsyncClient(timeout=self._timeout)
        return self._http

    async def close(self) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    async def _access_token(self) -> str:
        if self._token and time.monotonic() < self._token_expires:
            return self._token
        if not self._secret:
            raise KeycloakAdminError("token", None, "KEYCLOAK_ADMIN_CLIENT_SECRET is not set — ask the owner (R-EV-07)")
        resp = await self._client().post(
            f"{self.base}/realms/{self.realm}/protocol/openid-connect/token",
            data={"grant_type": "client_credentials", "client_id": self.client_id, "client_secret": self._secret})
        if resp.status_code != 200:
            raise KeycloakAdminError("token", resp.status_code)
        body = resp.json()
        self._token = body["access_token"]
        self._token_expires = time.monotonic() + max(10, int(body.get("expires_in", 60)) - 30)
        return self._token

    async def _req(self, op: str, method: str, path: str, *, ok=(200, 201, 204), **kw) -> httpx.Response:
        from shared.observability.metrics import KEYCLOAK_ADMIN_CALLS_TOTAL

        try:
            token = await self._access_token()
            resp = await self._client().request(method, f"{self.base}/admin/realms/{self.realm}{path}",
                                                headers={"Authorization": f"Bearer {token}"}, **kw)
        except KeycloakAdminError:
            KEYCLOAK_ADMIN_CALLS_TOTAL.labels(op=op, outcome="error").inc()
            raise
        except httpx.HTTPError as exc:
            KEYCLOAK_ADMIN_CALLS_TOTAL.labels(op=op, outcome="error").inc()
            logger.error("keycloak_admin_unreachable", op=op, error_type=type(exc).__name__)
            raise KeycloakAdminError(op, None) from exc
        if resp.status_code == 409:
            KEYCLOAK_ADMIN_CALLS_TOTAL.labels(op=op, outcome="conflict").inc()
            raise KeycloakConflict(op, 409)
        if resp.status_code == 404:
            KEYCLOAK_ADMIN_CALLS_TOTAL.labels(op=op, outcome="not_found").inc()
            raise KeycloakAdminError(op, 404)
        if resp.status_code not in ok:
            KEYCLOAK_ADMIN_CALLS_TOTAL.labels(op=op, outcome="error").inc()
            logger.error("keycloak_admin_failed", op=op, status=resp.status_code)
            raise KeycloakAdminError(op, resp.status_code)
        KEYCLOAK_ADMIN_CALLS_TOTAL.labels(op=op, outcome="ok").inc()
        return resp

    # ------------------------------------------------------------------ users
    @staticmethod
    def _user(raw: dict, roles: list[str]) -> KcUser:
        attrs = raw.get("attributes") or {}
        tenant = (attrs.get("tenant_id") or [None])[0]
        return KcUser(id=raw["id"], username=raw.get("username", ""), email=raw.get("email"),
                      first_name=raw.get("firstName"), last_name=raw.get("lastName"),
                      enabled=bool(raw.get("enabled")), tenant_id=tenant, roles=roles,
                      created_ms=raw.get("createdTimestamp"))

    async def realm_roles_of(self, user_id: str) -> list[str]:
        resp = await self._req("user_roles", "GET", f"/users/{user_id}/role-mappings/realm")
        return sorted(r["name"] for r in resp.json())

    async def get_user(self, user_id: str) -> KcUser:
        resp = await self._req("get_user", "GET", f"/users/{user_id}", params={"userProfileMetadata": "false"})
        return self._user(resp.json(), await self.realm_roles_of(user_id))

    async def list_users(self, tenant_id: str, *, max_results: int = 1000) -> list[KcUser]:
        """Users whose tenant_id attribute equals ``tenant_id`` (exact match re-checked here)."""
        resp = await self._req("list_users", "GET", "/users",
                               params={"q": f"tenant_id:{tenant_id}", "briefRepresentation": "false",
                                       "max": str(max_results)})
        out = []
        for raw in resp.json():
            if (raw.get("attributes") or {}).get("tenant_id") == [tenant_id]:
                out.append(self._user(raw, await self.realm_roles_of(raw["id"])))
        return out

    async def workspace_ids(self, *, page_size: int = 500) -> dict[str, int]:
        """Every ``tenant_id`` carried by an account in the realm, with its number of ENABLED accounts.
        Used to register workspaces that exist in Keycloak but not in the platform registry (e.g.
        accounts seeded by the realm file). Accounts without a workspace are skipped."""
        found: dict[str, int] = {}
        first = 0
        while True:
            resp = await self._req("list_all_users", "GET", "/users",
                                   params={"first": str(first), "max": str(page_size),
                                           "briefRepresentation": "false"})
            page = resp.json()
            for raw in page:
                tenant = ((raw.get("attributes") or {}).get("tenant_id") or [None])[0]
                if tenant:
                    found[tenant] = found.get(tenant, 0) + (1 if raw.get("enabled") else 0)
            if len(page) < page_size:
                return found
            first += page_size

    async def create_user(self, *, tenant_id: str, email: str, first_name: str, last_name: str,
                          role: str) -> tuple[KcUser, str]:
        """New user of ``tenant_id`` with one realm role and a temporary password (must change)."""
        password = temporary_password()
        resp = await self._req("create_user", "POST", "/users", json={
            "username": email, "email": email, "firstName": first_name, "lastName": last_name, "enabled": True,
            # the admin entered this address: it counts as verified, so the realm's verifyEmail
            # setting (F04 founder self-registration) applies only to self-registered accounts
            "emailVerified": True, "attributes": {"tenant_id": [tenant_id]},
            "credentials": [{"type": "password", "value": password, "temporary": True}],
            "requiredActions": ["UPDATE_PASSWORD"]})
        user_id = resp.headers["Location"].rstrip("/").rsplit("/", 1)[-1]
        await self.set_realm_role(user_id, role, remove=())
        user = await self.get_user(user_id)
        if user.tenant_id != tenant_id:            # the user profile dropped the attribute: undo, fail loudly
            await self.delete_user(user_id)
            raise KeycloakAdminError("create_user", None, "tenant_id attribute was not stored (user profile)")
        return user, password

    async def assign_workspace(self, user_id: str, tenant_id: str) -> KcUser:
        """F04 onboarding: give a workspace-less (self-registered) user its tenant. Refuses a user
        that already has one (409) so onboarding can never move an account between workspaces."""
        raw = (await self._req("get_user", "GET", f"/users/{user_id}",
                               params={"userProfileMetadata": "false"})).json()
        if ((raw.get("attributes") or {}).get("tenant_id") or [None])[0]:
            raise KeycloakConflict("assign_workspace", 409)
        rep = {k: raw[k] for k in ("username", "email", "firstName", "lastName", "enabled", "emailVerified")
               if k in raw}
        rep["attributes"] = {**(raw.get("attributes") or {}), "tenant_id": [tenant_id]}
        await self._req("assign_workspace", "PUT", f"/users/{user_id}", json=rep)
        user = await self.get_user(user_id)
        if user.tenant_id != tenant_id:
            raise KeycloakAdminError("assign_workspace", None, "tenant_id attribute was not stored (user profile)")
        return user

    async def _role(self, name: str) -> dict:
        return (await self._req("get_role", "GET", f"/roles/{name}")).json()

    async def set_realm_role(self, user_id: str, role: str, *, remove: tuple[str, ...] | list[str]) -> None:
        """Grant ``role`` and revoke the realm roles in ``remove``."""
        current = set(await self.realm_roles_of(user_id))
        drop = [await self._role(r) for r in remove if r in current and r != role]
        if drop:
            await self._req("unmap_roles", "DELETE", f"/users/{user_id}/role-mappings/realm", json=drop)
        if role not in current:
            await self._req("map_role", "POST", f"/users/{user_id}/role-mappings/realm", json=[await self._role(role)])

    async def set_enabled(self, user_id: str, enabled: bool) -> None:
        await self._req("set_enabled", "PUT", f"/users/{user_id}", json={"enabled": enabled})
        if not enabled:
            await self._req("logout", "POST", f"/users/{user_id}/logout")

    async def delete_user(self, user_id: str) -> None:
        await self._req("delete_user", "DELETE", f"/users/{user_id}")
