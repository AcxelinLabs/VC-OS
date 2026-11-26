"""Platform-operator tenant erasure (specs F01-T11, F01-NR-13, TC-SEC-08).

POST /v1/admin/tenants/{target_tenant_id}/erasure  {"confirm_tenant_id": "...", "dry_run": true}

Who: role ``platform_operator`` AND the caller's (verified) tenant is the platform tenant
(``PLATFORM_TENANT_ID``, default ``vcos-platform``). Everyone else gets 403 before anything
is looked up. Safety: the tenant id must be typed twice, ``dry_run`` defaults to true, and
the platform tenant itself cannot be erased.

Audit: written to the PLATFORM tenant's audit log before and after, with a hash of the
tenant id and per-store counts only — no content and no plain tenant id. If the "requested"
audit entry cannot be written, nothing is erased.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.jwt_policy import is_valid_tenant_id
from shared.auth.middleware import CurrentUser, _deny, get_current_user
from shared.db.session import get_tenant_db

from app.core.erasure import TenantEraser, tenant_hash
from app.core.erasure_wiring import get_eraser
from app.models.audit_log import AuditLog

router = APIRouter(prefix="/v1/admin", tags=["admin"])
OPERATOR_ROLE = "platform_operator"


def platform_tenant() -> str:
    from shared.auth.platform import platform_tenant_id

    return platform_tenant_id()


async def require_platform_operator(
    user: Annotated[CurrentUser, Depends(get_current_user)], request: Request
) -> CurrentUser:
    if OPERATOR_ROLE not in user.roles or user.tenant_id != platform_tenant():
        raise _deny(request, "not_platform_operator", status.HTTP_403_FORBIDDEN, "Forbidden", user)
    return user


class ErasureRequest(BaseModel):
    confirm_tenant_id: str
    dry_run: bool = True


class ErasureResponse(BaseModel):
    erasure_id: str
    tenant_ref: str
    dry_run: bool
    status: str
    stores: dict[str, dict[str, Any]]


async def _audit(db: AsyncSession, user: CurrentUser, request: Request, action: str, ref: str,
                 metadata: dict[str, Any]) -> None:
    db.add(AuditLog(tenant_id=user.tenant_id, user_id=user.sub, action=action, resource_type="tenant",
                    resource_id=ref, ip_address=request.client.host if request.client else None,
                    user_agent=request.headers.get("user-agent"), metadata_json=metadata))
    await db.commit()  # must succeed — errors propagate and stop the erasure


@router.post("/tenants/{target_tenant_id}/erasure", response_model=ErasureResponse)
async def erase_tenant(
    target_tenant_id: str,
    body: ErasureRequest,
    request: Request,
    user: Annotated[CurrentUser, Depends(require_platform_operator)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],  # bound to the PLATFORM tenant (audit only)
    eraser: Annotated[TenantEraser, Depends(get_eraser)],
) -> ErasureResponse:
    tenant_id = target_tenant_id  # the tenant to erase — NOT the caller's tenant
    if not is_valid_tenant_id(tenant_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid tenant id")
    if body.confirm_tenant_id != tenant_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "confirm_tenant_id does not match")
    if tenant_id == platform_tenant():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The platform tenant cannot be erased")

    ref = tenant_hash(tenant_id)
    await _audit(db, user, request, "tenant.erasure.requested", ref, {"dry_run": body.dry_run})
    report = await eraser.erase(tenant_id, dry_run=body.dry_run)
    summary = {name: {k: v for k, v in s.items() if k in ("state", "error_type")} | (
        {"count": sum(s["count"].values()) if isinstance(s.get("count"), dict) else s.get("count")}
        if "count" in s else {}) for name, s in report.stores.items()}
    await _audit(db, user, request, f"tenant.erasure.{report.status}", ref,
                 {"erasure_id": report.erasure_id, "dry_run": report.dry_run, "stores": summary})
    return ErasureResponse(**report.__dict__)
