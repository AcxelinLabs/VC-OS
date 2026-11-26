"""Startup workspaces: founder onboarding, consent, workspace info and deletion (specs F04).

POST /v1/startup/onboard            workspace-less founder (startup client, verified e-mail) → new workspace
GET  /v1/startup/workspace          signed-in startup user: workspace, role, consent status
POST /v1/startup/consent            signed-in startup user accepts the current terms + data notice
POST /v1/startup/workspace/delete   startup admin: erase the whole workspace (typed confirmation)

Owner decisions 2026-11-23: same realm, separate client ``vc-os-startup``; a self-registered account
has NO workspace until it onboards here (F04-NR-11). Startup and VC tenants never exchange data
(R-TEN-07): nothing here reads or writes a VC tenant.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.console import get_keycloak_admin, get_publisher, get_session_factory
from app.core.audit import write_audit_log
from app.core.erasure import TenantEraser
from app.core.erasure_wiring import get_eraser
from app.core.keycloak_admin import KeycloakAdmin, KeycloakAdminError, KeycloakConflict
from app.models.admin_console import PlatformTenant, TenantSettings
from app.models.startup import ConsentRecord, StartupSignupAttempt
from shared.auth.jwt_policy import SANDBOX_PREFIX, PendingFounder, TenantClass
from shared.auth.middleware import CurrentUser, _deny, get_current_user, get_pending_founder
from shared.auth.platform import platform_tenant_id
from shared.db.session import tenant_session
from shared.events.schemas import TenantSettingsChangedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/v1/startup", tags=["startup"])

# Current versions of the documents a founder accepts (F04-NR-07) — one definition, shared with the
# ingestion upload gate.
from shared.tenancy.consent import CONSENT_DOCUMENTS, DATA_NOTICE_VERSION, TERMS_VERSION  # noqa: E402

MAX_ATTEMPTS_PER_USER_PER_HOUR = 5
MAX_ATTEMPTS_PER_ADDRESS_PER_HOUR = 20


def _hash(value: str) -> str:
    key = os.getenv("VCOS_RATE_LIMIT_KEY", "vcos-dev-only-rate-limit-key").encode()
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()


def _client_address(request: Request) -> str:
    # The first X-Forwarded-For hop when a proxy (the frontend) forwards the request; it can be
    # forged, so it only adds to the per-user limit, which cannot.
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


async def require_startup_user(user: Annotated[CurrentUser, Depends(get_current_user)], request: Request) -> CurrentUser:
    if user.tenant_class != TenantClass.STARTUP:
        raise _deny(request, "not_startup_workspace", status.HTTP_403_FORBIDDEN, "Forbidden", user)
    return user


async def require_startup_admin(user: Annotated[CurrentUser, Depends(require_startup_user)], request: Request) -> CurrentUser:
    if "admin" not in user.roles:
        raise _deny(request, "missing_role", status.HTTP_403_FORBIDDEN, "Requires the workspace admin role", user)
    return user


Kc = Annotated[KeycloakAdmin, Depends(get_keycloak_admin)]


# ------------------------------------------------------------------ schemas
class OnboardRequest(BaseModel):
    company_name: str | None = Field(default=None, max_length=120)
    accept_terms_version: str = Field(min_length=1, max_length=32)
    accept_data_notice_version: str = Field(min_length=1, max_length=32)


class WorkspaceOut(BaseModel):
    tenant_id: str
    display_name: str
    role: Literal["admin", "viewer"]
    consent_current: bool
    terms_version: str = TERMS_VERSION
    data_notice_version: str = DATA_NOTICE_VERSION


class ConsentRequest(BaseModel):
    accept_terms_version: str
    accept_data_notice_version: str


class DeleteRequest(BaseModel):
    confirm: str = Field(description='Type "DELETE" to confirm')


def _check_versions(terms: str, notice: str) -> None:
    if terms != TERMS_VERSION or notice != DATA_NOTICE_VERSION:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "The terms or the data notice changed. Reload the page and accept the current versions.")


async def _consent_current(db, tenant_id: str, user_sub: str) -> bool:
    rows = (await db.execute(select(ConsentRecord.document, ConsentRecord.version).where(
        ConsentRecord.tenant_id == tenant_id, ConsentRecord.user_id == user_sub))).all()
    accepted = {(r.document, r.version) for r in rows}
    return all((doc, ver) in accepted for doc, ver in CONSENT_DOCUMENTS.items())


def _consent_rows(tenant_id: str, user_sub: str) -> list[ConsentRecord]:
    return [ConsentRecord(id=uuid.uuid4(), tenant_id=tenant_id, user_id=user_sub, document=doc, version=ver)
            for doc, ver in CONSENT_DOCUMENTS.items()]


# ------------------------------------------------------------------ onboarding
@router.get("/consent-documents")
async def consent_documents() -> dict:
    """The document versions a founder accepts (public: versions only, no user data)."""
    return {"terms_version": TERMS_VERSION, "data_notice_version": DATA_NOTICE_VERSION}


@router.post("/onboard", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
async def onboard(body: OnboardRequest, request: Request, founder: Annotated[PendingFounder, Depends(get_pending_founder)],
                  kc: Kc, sessions=Depends(get_session_factory), publish=Depends(get_publisher)) -> WorkspaceOut:
    """Create the founder's own NEW startup workspace (F04-NR-02/07/11/12)."""
    from shared.observability.metrics import STARTUP_ONBOARDING_TOTAL

    platform = platform_tenant_id()
    sub_h, ip_h = _hash(founder.sub), _hash(_client_address(request))
    since = datetime.now(timezone.utc) - timedelta(hours=1)
    async with tenant_session(platform, sessions) as pdb:
        per_user = (await pdb.execute(select(func.count()).select_from(StartupSignupAttempt).where(
            StartupSignupAttempt.sub_hash == sub_h, StartupSignupAttempt.created_at >= since))).scalar_one()
        per_address = (await pdb.execute(select(func.count()).select_from(StartupSignupAttempt).where(
            StartupSignupAttempt.ip_hash == ip_h, StartupSignupAttempt.created_at >= since))).scalar_one()
        limited = per_user >= MAX_ATTEMPTS_PER_USER_PER_HOUR or per_address >= MAX_ATTEMPTS_PER_ADDRESS_PER_HOUR
        pdb.add(StartupSignupAttempt(id=uuid.uuid4(), tenant_id=platform, sub_hash=sub_h, ip_hash=ip_h,
                                     outcome="refused" if limited else "started"))
    if limited:
        STARTUP_ONBOARDING_TOTAL.labels(outcome="rate_limited").inc()
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Try again in an hour.")
    try:
        _check_versions(body.accept_terms_version, body.accept_data_notice_version)
    except HTTPException:
        STARTUP_ONBOARDING_TOTAL.labels(outcome="no_consent").inc()
        raise

    tenant_id = f"{SANDBOX_PREFIX}{uuid.uuid4().hex}"
    display = (body.company_name or "").strip() or "My startup"
    try:
        await kc.assign_workspace(founder.sub, tenant_id)
        await kc.set_realm_role(founder.sub, "admin", remove=())
    except KeycloakConflict:
        STARTUP_ONBOARDING_TOTAL.labels(outcome="already_has_workspace").inc()
        raise HTTPException(status.HTTP_409_CONFLICT, "This account already belongs to a workspace.") from None
    except KeycloakAdminError:
        STARTUP_ONBOARDING_TOTAL.labels(outcome="failed").inc()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                            "The identity service did not complete the request; no workspace was created.") from None
    try:
        async with tenant_session(platform, sessions) as pdb:
            pdb.add(PlatformTenant(id=uuid.uuid4(), tenant_id=platform, subject_tenant_id=tenant_id,
                                   display_name=display, tenant_class="startup", plan="free", status="active",
                                   created_by=founder.sub))
            await write_audit_log(pdb, platform, founder.sub, "startup.onboard", "tenant", None,
                                  metadata={"tenant_class": "startup"})
        async with tenant_session(tenant_id, sessions) as tdb:
            tdb.add_all(_consent_rows(tenant_id, founder.sub))
            tdb.add(TenantSettings(id=uuid.uuid4(), tenant_id=tenant_id, ai_policy="default",
                                   web_research_enabled=True, version=1, updated_by=founder.sub))
            await write_audit_log(tdb, tenant_id, founder.sub, "consent.accept", "consent", None,
                                  metadata=dict(CONSENT_DOCUMENTS))
    except Exception:
        # the database part failed: undo the Keycloak assignment so the account stays workspace-less
        STARTUP_ONBOARDING_TOTAL.labels(outcome="failed").inc()
        logger.error("startup_onboarding_failed", stage="database")
        try:
            await _clear_workspace(kc, founder.sub)          # the founder's account itself is kept
        except KeycloakAdminError:
            logger.error("startup_onboarding_rollback_failed")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The workspace could not be created. Try again.") from None
    publish(KafkaTopic.TENANT_SETTINGS_CHANGED, TenantSettingsChangedEvent(
        tenant_id=tenant_id, version=1, ai_policy="default", changed_by=founder.sub), tenant_id)
    STARTUP_ONBOARDING_TOTAL.labels(outcome="created").inc()
    logger.info("startup_workspace_created", role="admin")
    return WorkspaceOut(tenant_id=tenant_id, display_name=display, role="admin", consent_current=True)


async def _clear_workspace(kc: KeycloakAdmin, user_id: str) -> None:
    raw = (await kc._req("get_user", "GET", f"/users/{user_id}", params={"userProfileMetadata": "false"})).json()
    attrs = {k: v for k, v in (raw.get("attributes") or {}).items() if k != "tenant_id"}
    rep = {k: raw[k] for k in ("username", "email", "firstName", "lastName", "enabled", "emailVerified") if k in raw}
    rep["attributes"] = attrs
    await kc._req("clear_workspace", "PUT", f"/users/{user_id}", json=rep)


# ------------------------------------------------------------------ workspace
@router.get("/workspace", response_model=WorkspaceOut)
async def workspace(user: Annotated[CurrentUser, Depends(require_startup_user)],
                    sessions=Depends(get_session_factory)) -> WorkspaceOut:
    async with tenant_session(platform_tenant_id(), sessions) as pdb:
        entry = (await pdb.execute(select(PlatformTenant).where(
            PlatformTenant.tenant_id == platform_tenant_id(),
            PlatformTenant.subject_tenant_id == user.tenant_id))).scalar_one_or_none()
    async with tenant_session(user.tenant_id, sessions) as tdb:
        current = await _consent_current(tdb, user.tenant_id, user.sub)
    return WorkspaceOut(tenant_id=user.tenant_id, display_name=entry.display_name if entry else "My startup",
                        role="admin" if "admin" in user.roles else "viewer", consent_current=current)


@router.post("/consent", response_model=WorkspaceOut)
async def consent(body: ConsentRequest, user: Annotated[CurrentUser, Depends(require_startup_user)],
                  sessions=Depends(get_session_factory)) -> WorkspaceOut:
    _check_versions(body.accept_terms_version, body.accept_data_notice_version)
    async with tenant_session(user.tenant_id, sessions) as tdb:
        if not await _consent_current(tdb, user.tenant_id, user.sub):
            existing = {(r.document, r.version) for r in (await tdb.execute(select(
                ConsentRecord.document, ConsentRecord.version).where(
                ConsentRecord.tenant_id == user.tenant_id, ConsentRecord.user_id == user.sub))).all()}
            tdb.add_all([r for r in _consent_rows(user.tenant_id, user.sub) if (r.document, r.version) not in existing])
            await write_audit_log(tdb, user.tenant_id, user.sub, "consent.accept", "consent", None,
                                  metadata=dict(CONSENT_DOCUMENTS))
    return await workspace(user, sessions)


@router.post("/workspace/delete", status_code=status.HTTP_202_ACCEPTED)
async def delete_workspace(body: DeleteRequest, user: Annotated[CurrentUser, Depends(require_startup_admin)],
                           kc: Kc, sessions=Depends(get_session_factory),
                           eraser: TenantEraser = Depends(get_eraser)) -> dict:
    """F04-NR-08: erase the whole startup workspace (all stores, F01-T11), remove its user accounts
    and confirm by e-mail. Whole-tenant erasure is the only way a startup's documents are removed
    (owner decision D8)."""
    from app.core import mailer

    if body.confirm != "DELETE":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, 'Type DELETE to confirm.')
    tenant_id = user.tenant_id
    async with tenant_session(platform_tenant_id(), sessions) as pdb:
        await write_audit_log(pdb, platform_tenant_id(), user.sub, "startup.workspace_delete.requested", "tenant",
                              None, metadata={"tenant_class": "startup"})
    report = await eraser.erase(tenant_id, dry_run=False)
    if report.status != "completed":
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "The workspace could not be fully erased; an operator was alerted. Nothing else was changed.")
    members = await kc.list_users(tenant_id)
    for member in members:
        await kc.delete_user(member.id)
    async with tenant_session(platform_tenant_id(), sessions) as pdb:
        await write_audit_log(pdb, platform_tenant_id(), user.sub, "startup.workspace_delete.completed", "tenant",
                              None, metadata={"erasure_id": report.erasure_id, "users_removed": len(members)})
    if user.email:
        await mailer.send_template(user.email, "workspace_deleted",
                                   date=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    return {"status": "deleted", "erasure_id": report.erasure_id, "users_removed": len(members)}
