"""Administration console API (specs F29-NR-01…10).

Tenant admin (own tenant only):  /v1/tenant/users…, /v1/tenant/settings
Every signed-in user:            /v1/notifications…
Platform (platform tenant only): /v1/platform/tenants…  (platform_admin; read also platform_viewer)

The caller's tenant always comes from the verified token. Responses carry no tenant content.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import notifications as notes
from app.core.audit import write_audit_log
from app.core.keycloak_admin import KcUser, KeycloakAdmin, KeycloakAdminError, KeycloakConflict
from app.core.user_admin import Actor, RuleViolation, UserAdmin, UserNotFound, allowed_roles, tenant_role
from app.models.admin_console import PlatformTenant, TenantSettings
from shared.auth.jwt_policy import TenantClass, is_valid_tenant_id, tenant_class_of
from shared.auth.middleware import CurrentUser, _deny, get_current_user, require_roles
from shared.auth.platform import PLATFORM_ADMIN, PLATFORM_VIEWER, has_platform_role, platform_tenant_id
from shared.db.session import get_tenant_db, tenant_session
from shared.events.schemas import TenantSettingsChangedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/v1", tags=["console"])

_kc: KeycloakAdmin | None = None


def get_keycloak_admin() -> KeycloakAdmin:
    global _kc
    if _kc is None:
        _kc = KeycloakAdmin()
    return _kc


def get_session_factory():
    """Session factory for writes in ANOTHER tenant's session (new tenant's settings); overridable in tests."""
    from shared.db.session import TenantSessionLocal

    return TenantSessionLocal


def get_publisher():
    from shared.events.producer import kafka_producer

    return kafka_producer.publish


Admin = Annotated[CurrentUser, Depends(require_roles("admin"))]
Db = Annotated[AsyncSession, Depends(get_tenant_db)]
Kc = Annotated[KeycloakAdmin, Depends(get_keycloak_admin)]


def _kc_error(exc: KeycloakAdminError) -> HTTPException:
    if isinstance(exc, KeycloakConflict):
        return HTTPException(status.HTTP_409_CONFLICT, "A user with this e-mail already exists.")
    return HTTPException(status.HTTP_502_BAD_GATEWAY, "The identity service did not complete the request; nothing was changed.")


# ------------------------------------------------------------------ schemas
class UserOut(BaseModel):
    id: str
    email: str | None
    first_name: str | None
    last_name: str | None
    role: str | None
    enabled: bool


def _out(u: KcUser) -> UserOut:
    return UserOut(id=u.id, email=u.email, first_name=u.first_name, last_name=u.last_name,
                   role=tenant_role(u), enabled=u.enabled)


class UsersOut(BaseModel):
    users: list[UserOut]
    assignable_roles: list[str]


EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class NewUser(BaseModel):
    email: str = Field(pattern=EMAIL, max_length=254)
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    role: str


class CreatedUser(BaseModel):
    user: UserOut
    temporary_password: str          # shown once; the user must change it at first sign-in


class UserChange(BaseModel):
    role: str | None = None
    enabled: bool | None = None


class SettingsIn(BaseModel):
    ai_policy: Literal["default", "self_hosted_only"]
    retention_days: int | None = Field(default=None, ge=30, le=3650)
    web_research_enabled: bool
    monthly_budget_usd: float | None = Field(default=None, ge=0, le=1_000_000)
    version: int = Field(ge=0, description="the version you edited (optimistic locking)")


class SettingsOut(SettingsIn):
    updated_by: str | None
    updated_at: datetime | None


class NotificationOut(BaseModel):
    id: str
    kind: str
    title: str
    link: str | None
    created_at: datetime
    read: bool


class NotificationsOut(BaseModel):
    items: list[NotificationOut]
    unread: int


class MarkRead(BaseModel):
    ids: list[uuid.UUID] | None = None   # None = all


class TenantOut(BaseModel):
    tenant_id: str
    display_name: str
    tenant_class: str
    plan: str
    status: str
    created_at: datetime
    created_by: str


class NewTenant(BaseModel):
    tenant_id: str = Field(min_length=3, max_length=100)
    display_name: str = Field(min_length=1, max_length=120)
    plan: str = Field(default="standard", pattern=r"^[a-z0-9_-]{1,32}$")
    admin_email: str = Field(pattern=EMAIL, max_length=254)
    admin_first_name: str = Field(min_length=1, max_length=80)
    admin_last_name: str = Field(min_length=1, max_length=80)


class CreatedTenant(BaseModel):
    tenant: TenantOut
    admin: UserOut
    temporary_password: str


class TenantChange(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    plan: str | None = Field(default=None, pattern=r"^[a-z0-9_-]{1,32}$")
    status: Literal["active", "suspended"] | None = None


# ------------------------------------------------------------------ tenant users (NR-04/05/06)
@router.get("/tenant/users", response_model=UsersOut)
async def list_users(user: Admin, db: Db, kc: Kc) -> UsersOut:
    try:
        users = await UserAdmin(kc, db, Actor(user.tenant_id, user.sub)).list_users()
    except KeycloakAdminError as exc:
        raise _kc_error(exc) from None
    users.sort(key=lambda u: (u.email or u.username))
    return UsersOut(users=[_out(u) for u in users], assignable_roles=list(allowed_roles(user.tenant_id)))


@router.post("/tenant/users", response_model=CreatedUser, status_code=status.HTTP_201_CREATED)
async def create_user(body: NewUser, user: Admin, db: Db, kc: Kc) -> CreatedUser:
    try:
        created, password = await UserAdmin(kc, db, Actor(user.tenant_id, user.sub)).create(
            email=str(body.email).lower(), first_name=body.first_name, last_name=body.last_name, role=body.role)
    except RuleViolation as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, exc.message) from None
    except KeycloakAdminError as exc:
        raise _kc_error(exc) from None
    return CreatedUser(user=_out(created), temporary_password=password)


@router.patch("/tenant/users/{user_id}", response_model=UserOut)
async def change_user(user_id: str, body: UserChange, user: Admin, db: Db, kc: Kc) -> UserOut:
    admin = UserAdmin(kc, db, Actor(user.tenant_id, user.sub))
    try:
        result = None
        if body.role is not None:
            result = await admin.change_role(user_id, body.role)
        if body.enabled is not None:
            result = await admin.set_enabled(user_id, body.enabled)
        if result is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Nothing to change.")
    except UserNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found in your workspace.") from None
    except RuleViolation as exc:
        code = status.HTTP_409_CONFLICT if exc.code in ("LAST_ADMIN", "SELF_DISABLE") else status.HTTP_422_UNPROCESSABLE_ENTITY
        raise HTTPException(code, exc.message) from None
    except KeycloakAdminError as exc:
        raise _kc_error(exc) from None
    return _out(result)


@router.delete("/tenant/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_user(user_id: str, user: Admin, db: Db, kc: Kc) -> None:
    try:
        await UserAdmin(kc, db, Actor(user.tenant_id, user.sub)).remove(user_id)
    except UserNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found in your workspace.") from None
    except RuleViolation as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, exc.message) from None
    except KeycloakAdminError as exc:
        raise _kc_error(exc) from None


# ------------------------------------------------------------------ tenant settings (NR-07)
async def _settings_row(db: AsyncSession, tenant_id: str) -> TenantSettings | None:
    return (await db.execute(select(TenantSettings).where(TenantSettings.tenant_id == tenant_id))).scalar_one_or_none()


def _settings_out(row: TenantSettings | None) -> SettingsOut:
    if row is None:
        return SettingsOut(ai_policy="default", retention_days=None, web_research_enabled=True,
                           monthly_budget_usd=None, version=0, updated_by=None, updated_at=None)
    return SettingsOut(ai_policy=row.ai_policy, retention_days=row.retention_days,
                       web_research_enabled=row.web_research_enabled,
                       monthly_budget_usd=float(row.monthly_budget_usd) if row.monthly_budget_usd is not None else None,
                       version=row.version, updated_by=row.updated_by, updated_at=row.updated_at or row.created_at)


@router.get("/tenant/settings", response_model=SettingsOut)
async def get_settings(user: Admin, db: Db) -> SettingsOut:
    return _settings_out(await _settings_row(db, user.tenant_id))


@router.put("/tenant/settings", response_model=SettingsOut)
async def put_settings(body: SettingsIn, user: Admin, db: Db, publish=Depends(get_publisher)) -> SettingsOut:
    from shared.observability.metrics import ADMIN_ACTIONS_TOTAL
    from shared.tenancy.ai_policy import clear_cache

    if body.retention_days is not None and tenant_class_of(user.tenant_id) == TenantClass.STARTUP:
        # F30-NR-22 / owner decision D7 (2026-11-22): startup workspaces cannot delete evaluated documents
        ADMIN_ACTIONS_TOTAL.labels(action="settings.update", outcome="denied").inc()
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Startup workspaces cannot set a retention period: documents used in evaluations are kept.")
    row = await _settings_row(db, user.tenant_id)
    if (row.version if row else 0) != body.version:
        raise HTTPException(status.HTTP_409_CONFLICT, "The settings were changed by someone else. Reload and try again.")
    values = dict(ai_policy=body.ai_policy, retention_days=body.retention_days,
                  web_research_enabled=body.web_research_enabled, monthly_budget_usd=body.monthly_budget_usd,
                  updated_by=user.sub)
    if row is None:
        row = TenantSettings(id=uuid.uuid4(), tenant_id=user.tenant_id, version=1, **values)
        db.add(row)
    else:
        for k, v in values.items():
            setattr(row, k, v)
        row.version += 1
    await db.flush()
    await write_audit_log(db, user.tenant_id, user.sub, "settings.update", "tenant_settings", str(row.id),
                          metadata={"version": row.version, "ai_policy": body.ai_policy,
                                    "budget_set": body.monthly_budget_usd is not None})
    publish(KafkaTopic.TENANT_SETTINGS_CHANGED, TenantSettingsChangedEvent(
        tenant_id=user.tenant_id, version=row.version, ai_policy=body.ai_policy,
        monthly_budget_usd=body.monthly_budget_usd, web_research_enabled=body.web_research_enabled,
        retention_days=body.retention_days, changed_by=user.sub), user.tenant_id)
    clear_cache()
    ADMIN_ACTIONS_TOTAL.labels(action="settings.update", outcome="ok").inc()
    await db.refresh(row)
    return _settings_out(row)


# ------------------------------------------------------------------ notifications (NR-08)
Me = Annotated[CurrentUser, Depends(get_current_user)]


@router.get("/notifications", response_model=NotificationsOut)
async def list_notifications(user: Me, db: Db, unread_only: bool = False) -> NotificationsOut:
    rows = await notes.list_for(db, user.tenant_id, user.sub, list(user.roles), unread_only=unread_only)
    return NotificationsOut(
        items=[NotificationOut(id=str(n.id), kind=n.kind, title=n.title, link=n.link, created_at=n.created_at, read=r)
               for n, r in rows],
        unread=await notes.unread_count(db, user.tenant_id, user.sub, list(user.roles)))


@router.post("/notifications/read")
async def mark_notifications_read(body: MarkRead, user: Me, db: Db) -> dict:
    n = await notes.mark_read(db, user.tenant_id, user.sub, list(user.roles), body.ids)
    return {"marked": n}


# ------------------------------------------------------------------ platform registry (NR-01/02/03)
async def platform_reader(user: Me, request: Request) -> CurrentUser:
    if not has_platform_role(user, PLATFORM_ADMIN, PLATFORM_VIEWER):
        raise _deny(request, "not_platform_user", status.HTTP_403_FORBIDDEN, "Forbidden", user)
    return user


async def platform_admin(user: Me, request: Request) -> CurrentUser:
    if not has_platform_role(user, PLATFORM_ADMIN):
        raise _deny(request, "not_platform_admin", status.HTTP_403_FORBIDDEN, "Forbidden", user)
    return user


def _tenant_out(t: PlatformTenant) -> TenantOut:
    return TenantOut(tenant_id=t.subject_tenant_id, display_name=t.display_name, tenant_class=t.tenant_class,
                     plan=t.plan, status=t.status, created_at=t.created_at, created_by=t.created_by)


async def _registry_entry(db: AsyncSession, tenant_id: str) -> PlatformTenant | None:
    return (await db.execute(select(PlatformTenant).where(PlatformTenant.tenant_id == platform_tenant_id(),
                                                          PlatformTenant.subject_tenant_id == tenant_id))).scalar_one_or_none()


@router.get("/platform/tenants", response_model=list[TenantOut])
async def list_tenants(user: Annotated[CurrentUser, Depends(platform_reader)], db: Db) -> list[TenantOut]:
    rows = (await db.execute(select(PlatformTenant).where(PlatformTenant.tenant_id == platform_tenant_id())
                             .order_by(PlatformTenant.display_name))).scalars().all()
    return [_tenant_out(t) for t in rows]


@router.post("/platform/tenants", response_model=CreatedTenant, status_code=status.HTTP_201_CREATED)
async def create_tenant(body: NewTenant, user: Annotated[CurrentUser, Depends(platform_admin)], db: Db, kc: Kc,
                        publish=Depends(get_publisher), sessions=Depends(get_session_factory)) -> CreatedTenant:
    from shared.observability.metrics import ADMIN_ACTIONS_TOTAL

    tid = body.tenant_id
    if not is_valid_tenant_id(tid) or tid == platform_tenant_id() or not re.match(r"^[a-z0-9][a-z0-9:_-]+$", tid):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "Tenant ids use lower-case letters, digits, '-', '_' (startup workspaces: 'startup-sandbox:<id>').")
    if await _registry_entry(db, tid) is not None or await kc.list_users(tid):
        raise HTTPException(status.HTTP_409_CONFLICT, "This tenant id is already in use.")
    tenant_class = "startup" if tenant_class_of(tid) == TenantClass.STARTUP else "vc_firm"
    try:
        admin_user, password = await kc.create_user(tenant_id=tid, email=str(body.admin_email).lower(),
                                                    first_name=body.admin_first_name,
                                                    last_name=body.admin_last_name, role="admin")
    except KeycloakAdminError as exc:
        raise _kc_error(exc) from None
    entry = PlatformTenant(id=uuid.uuid4(), tenant_id=platform_tenant_id(), subject_tenant_id=tid,
                           display_name=body.display_name, tenant_class=tenant_class, plan=body.plan,
                           status="active", created_by=user.sub)
    db.add(entry)
    await db.flush()
    await write_audit_log(db, platform_tenant_id(), user.sub, "tenant.create", "tenant", str(entry.id),
                          metadata={"tenant_class": tenant_class, "plan": body.plan})
    # the new tenant's own default settings row, written in ITS tenant-bound session (RLS)
    async with tenant_session(tid, sessions) as tdb:
        tdb.add(TenantSettings(id=uuid.uuid4(), tenant_id=tid, ai_policy="default", web_research_enabled=True,
                               version=1, updated_by=user.sub))
        await write_audit_log(tdb, tid, user.sub, "tenant.created_by_platform", "tenant", None,
                              metadata={"first_admin": admin_user.id})
    publish(KafkaTopic.TENANT_SETTINGS_CHANGED, TenantSettingsChangedEvent(
        tenant_id=tid, version=1, ai_policy="default", changed_by=user.sub), tid)
    ADMIN_ACTIONS_TOTAL.labels(action="tenant.create", outcome="ok").inc()
    await db.refresh(entry)
    return CreatedTenant(tenant=_tenant_out(entry), admin=_out(admin_user), temporary_password=password)


@router.patch("/platform/tenants/{target_tenant_id}", response_model=TenantOut)
async def change_tenant(target_tenant_id: str, body: TenantChange, user: Annotated[CurrentUser, Depends(platform_admin)],
                        db: Db, kc: Kc) -> TenantOut:
    from shared.observability.metrics import ADMIN_ACTIONS_TOTAL

    # the tenant being changed (never the caller's own tenant selector — TC-SEC-02 naming)
    tenant_id = target_tenant_id
    entry = await _registry_entry(db, tenant_id)
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tenant not found.")
    if body.display_name is not None:
        entry.display_name = body.display_name
    if body.plan is not None:
        entry.plan = body.plan
    try:
        if body.status == "suspended" and entry.status != "suspended":
            users = [u for u in await kc.list_users(tenant_id) if u.enabled]
            for u in users:
                await kc.set_enabled(u.id, False)          # also ends the user's sessions
            entry.suspended_user_ids = [u.id for u in users]
            entry.status = "suspended"
        elif body.status == "active" and entry.status == "suspended":
            for uid in entry.suspended_user_ids or []:
                try:
                    await kc.set_enabled(uid, True)
                except KeycloakAdminError as exc:
                    if exc.status != 404:                  # a user removed meanwhile stays removed
                        raise
            entry.suspended_user_ids = None
            entry.status = "active"
    except KeycloakAdminError as exc:
        raise _kc_error(exc) from None
    await db.flush()
    await write_audit_log(db, platform_tenant_id(), user.sub, "tenant.update", "tenant", str(entry.id),
                          metadata={"status": entry.status, "plan": entry.plan})
    ADMIN_ACTIONS_TOTAL.labels(action="tenant.update", outcome="ok").inc()
    await db.refresh(entry)
    return _tenant_out(entry)


class RegistrySync(BaseModel):
    added: list[TenantOut]
    already_registered: int
    skipped_invalid: int


@router.post("/platform/tenants/sync", response_model=RegistrySync)
async def register_existing_tenants(user: Annotated[CurrentUser, Depends(platform_admin)], db: Db,
                                    kc: Kc) -> RegistrySync:
    """F29-NR-01 (gap found 2026-11-23): workspaces whose accounts exist in Keycloak but that were never
    created through the console (e.g. accounts seeded by the realm file) are missing from the registry,
    so they cannot be seen, suspended or reactivated. This adds them — ids and counts only, no tenant
    content. Display name = tenant id (rename later); plan "free" for startup workspaces, else "standard"."""
    from shared.observability.metrics import ADMIN_ACTIONS_TOTAL

    try:
        found = await kc.workspace_ids()
    except KeycloakAdminError as exc:
        ADMIN_ACTIONS_TOTAL.labels(action="tenant.sync", outcome="error").inc()
        raise _kc_error(exc) from None
    registered = set((await db.execute(select(PlatformTenant.subject_tenant_id).where(
        PlatformTenant.tenant_id == platform_tenant_id()))).scalars().all())
    added: list[PlatformTenant] = []
    already = invalid = 0
    for tid in sorted(found):
        if tid == platform_tenant_id():
            continue
        if tid in registered:
            already += 1
            continue
        if not is_valid_tenant_id(tid):
            invalid += 1
            continue
        startup = tenant_class_of(tid) == TenantClass.STARTUP
        entry = PlatformTenant(id=uuid.uuid4(), tenant_id=platform_tenant_id(), subject_tenant_id=tid,
                               display_name=tid, tenant_class="startup" if startup else "vc_firm",
                               plan="free" if startup else "standard", status="active", created_by=user.sub)
        db.add(entry)
        added.append(entry)
    await db.flush()
    await write_audit_log(db, platform_tenant_id(), user.sub, "tenant.registered_existing", "tenant", None,
                          metadata={"added": len(added), "already_registered": already, "skipped_invalid": invalid})
    ADMIN_ACTIONS_TOTAL.labels(action="tenant.sync", outcome="ok").inc()
    for entry in added:
        await db.refresh(entry)
    return RegistrySync(added=[_tenant_out(e) for e in added], already_registered=already, skipped_invalid=invalid)
