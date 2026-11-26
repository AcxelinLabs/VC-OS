"""Founder plans and Stripe billing API (specs F06-T05/T07).

GET  /v1/billing/plans     plans with limits, prices and whether they can be bought; the workspace's plan
POST /v1/billing/checkout  a Stripe-hosted Checkout URL (startup admins; no card data passes VC-OS)
POST /v1/billing/webhook   Stripe events — authenticated ONLY by the Stripe signature, processed once
"""

from __future__ import annotations

import os
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.jwt_policy import TenantClass, tenant_class_of
from shared.auth.middleware import CurrentUser, get_current_user, require_roles
from shared.billing.plans import plans
from shared.db.session import get_tenant_db
from shared.utils.logging import get_logger

from app.core import billing, quota

logger = get_logger(__name__)
router = APIRouter(prefix="/v1/billing", tags=["billing"])
APP_URL = os.getenv("VCOS_APP_URL", "http://localhost:3000")


def get_session_factory():
    from shared.db.session import TenantSessionLocal

    return TenantSessionLocal


class PlanOut(BaseModel):
    key: str
    title: str
    mode: str
    amount_usd: float | None
    limit: int | None
    purchasable: bool


class PlansOut(BaseModel):
    current: str
    window_days: int
    plans: list[PlanOut]
    quota: dict


class CheckoutIn(BaseModel):
    plan: Literal["pro", "launch"]


def _startup(user: CurrentUser) -> None:
    if tenant_class_of(user.tenant_id) != TenantClass.STARTUP:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Plans are for startup workspaces.")


@router.get("/plans", response_model=PlansOut)
async def list_plans(user: Annotated[CurrentUser, Depends(get_current_user)],
                     db: Annotated[AsyncSession, Depends(get_tenant_db)]) -> PlansOut:
    _startup(user)
    cfg = plans()
    st = await quota.state(db, user.tenant_id, "improvement_memo")
    return PlansOut(
        current=st.plan, window_days=cfg.window_days,
        plans=[PlanOut(key=k, title=p.title, mode=p.mode, amount_usd=p.amount_usd,
                       limit=p.limits.get("improvement_memo"), purchasable=p.purchasable())
               for k, p in cfg.plans.items()],
        quota={"used": st.used, "limit": st.limit, "remaining": max(0, st.limit - st.used),
               "resets_at": st.resets_at.isoformat() if st.resets_at else None})


@router.post("/checkout")
async def checkout(body: CheckoutIn, user: Annotated[CurrentUser, Depends(require_roles("admin"))]) -> dict:
    _startup(user)
    try:
        url = billing.create_checkout(user.tenant_id, user.email, body.plan, f"{APP_URL}/startup/plan")
    except billing.PlanNotPurchasable as exc:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "This plan is not available yet: its limits have not been set.") from exc
    except billing.BillingNotConfigured as exc:
        logger.error("billing_not_configured", reason=str(exc))
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Payments are not set up on this VC-OS installation yet.") from None
    return {"url": url}


@router.post("/webhook")
async def webhook(request: Request, sessions=Depends(get_session_factory)) -> dict:
    import stripe

    from shared.observability.metrics import BILLING_WEBHOOKS_TOTAL

    payload = await request.body()
    try:
        event = billing.verify_event(payload, request.headers.get("stripe-signature"))
    except billing.BillingNotConfigured as exc:
        BILLING_WEBHOOKS_TOTAL.labels(outcome="error").inc()
        logger.error("billing_not_configured", reason=str(exc))
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Webhook secret not configured.") from None
    except (stripe.SignatureVerificationError, ValueError):
        BILLING_WEBHOOKS_TOTAL.labels(outcome="bad_signature").inc()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid signature.") from None
    try:
        outcome = await billing.apply_event(event, sessions)
    except Exception as exc:
        BILLING_WEBHOOKS_TOTAL.labels(outcome="error").inc()
        logger.error("billing_webhook_failed", event_type=event["type"], error_type=type(exc).__name__)
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Event not processed; Stripe will retry.") from None
    BILLING_WEBHOOKS_TOTAL.labels(outcome=outcome).inc()
    return {"received": True, "outcome": outcome}
