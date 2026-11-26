"""Stripe billing for founder plans (specs F06-NR-05/06, rules F06-R-01/R-03; owner decision 2026-11-26:
Stripe TEST mode).

* Payment happens only on Stripe's hosted Checkout page: VC-OS never sees or stores card data.
* A plan changes only from a webhook whose Stripe signature verifies (``STRIPE_WEBHOOK_SECRET``), and
  each event id is processed once (``billing_events``, platform-owned, ``subject_tenant_id``).
* Test mode is enforced: a key that is not ``sk_test_…`` is refused, never used.
* Missing keys are an error that asks the owner (R-EV-07), never a silent "free".
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from shared.auth.jwt_policy import TenantClass, tenant_class_of
from shared.auth.platform import platform_tenant_id
from shared.billing.plans import plans
from shared.db.session import tenant_session
from shared.utils.logging import get_logger

from app.core.audit import write_audit_log
from app.models.admin_console import PlatformTenant
from app.models.billing import BillingEvent, TenantPlan

logger = get_logger(__name__)


class BillingNotConfigured(RuntimeError):
    """No usable Stripe TEST key / webhook secret / price id — ask the owner (R-EV-07)."""


class PlanNotPurchasable(ValueError):
    pass


def stripe_client():
    import stripe

    key = os.getenv("STRIPE_SECRET_KEY", "").strip()
    if not key:
        raise BillingNotConfigured("STRIPE_SECRET_KEY is not set — ask the owner for the Stripe TEST key")
    if not key.startswith(("sk_test_", "rk_test_")):
        raise BillingNotConfigured("only a Stripe TEST key is accepted (owner decision 2026-11-26)")
    return stripe.StripeClient(key)


def price_id(plan_key: str) -> str:
    plan = plans().plans.get(plan_key)
    if plan is None or not plan.purchasable():
        raise PlanNotPurchasable(f"plan '{plan_key}' cannot be bought (unknown, free, or its limits are not set yet)")
    value = os.getenv(plan.price_env or "", "").strip()
    if not value.startswith("price_"):
        raise BillingNotConfigured(f"{plan.price_env} is not set — run tools/billing/stripe_setup.py and add it to .env")
    return value


def create_checkout(tenant_id: str, user_email: str | None, plan_key: str, return_url: str) -> str:
    """A Stripe-hosted Checkout URL for ``plan_key``. The workspace id travels in Stripe metadata and comes
    back only inside a signed event."""
    plan = plans().plans[plan_key] if plan_key in plans().plans else None
    price = price_id(plan_key)
    meta = {"vcos_tenant_id": tenant_id, "vcos_plan": plan_key}
    params: dict = {
        "mode": "subscription" if plan.mode == "subscription" else "payment",
        "line_items": [{"price": price, "quantity": 1}],
        "success_url": f"{return_url}?checkout=success",
        "cancel_url": f"{return_url}?checkout=cancelled",
        "client_reference_id": tenant_id,
        "metadata": meta,
    }
    if user_email:
        params["customer_email"] = user_email
    if plan.mode == "subscription":
        params["subscription_data"] = {"metadata": meta}
    else:
        params["payment_intent_data"] = {"metadata": meta}
    session = stripe_client().v1.checkout.sessions.create(params=params)
    return session.url


def verify_event(payload: bytes, signature: str | None) -> dict:
    """The event (plain dict) if its Stripe signature verifies, else ``stripe.SignatureVerificationError``.
    The dict is the VERIFIED payload itself (Stripe SDK 17 event objects are not dicts)."""
    import json

    import stripe

    secret = os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()
    if not secret.startswith("whsec_"):
        raise BillingNotConfigured("STRIPE_WEBHOOK_SECRET is not set — run 'stripe listen' and add its whsec_ value")
    stripe.Webhook.construct_event(payload, signature, secret)       # raises unless the signature verifies
    return json.loads(payload)


def _meta(obj) -> dict:
    meta = obj.get("metadata") or {}
    if not meta.get("vcos_tenant_id"):                      # invoices carry the subscription's metadata
        meta = ((obj.get("subscription_details") or {}).get("metadata")) or meta
    return dict(meta)


_SUB_STATUS = {"active": "active", "trialing": "active", "past_due": "past_due", "unpaid": "past_due",
               "canceled": "canceled", "incomplete_expired": "canceled"}


async def apply_event(event, sessions, now: datetime | None = None) -> str:
    """Process a VERIFIED event once. Returns processed | duplicate | ignored."""
    now = now or datetime.now(tz=timezone.utc)
    obj = event["data"]["object"]
    meta = _meta(obj)
    tenant = meta.get("vcos_tenant_id")
    kind = event["type"]
    if tenant and tenant_class_of(tenant) != TenantClass.STARTUP:
        tenant = None                                       # plans exist only for startup workspaces
    plan_key = meta.get("vcos_plan")
    plan = plans().plans.get(plan_key or "")
    # Decide BEFORE writing anything (found with a real Stripe delivery 2026-11-26: an event for a plan that
    # cannot be bought used to create a Free row for whatever workspace id the event named).
    async with tenant_session(platform_tenant_id(), sessions) as pdb:
        registered = tenant is not None and (await pdb.execute(select(PlatformTenant.id).where(
            PlatformTenant.tenant_id == platform_tenant_id(),
            PlatformTenant.subject_tenant_id == tenant))).first() is not None
    row = None
    if registered:
        async with tenant_session(tenant, sessions) as db:
            row = (await db.execute(select(TenantPlan).where(TenantPlan.tenant_id == tenant))).scalar_one_or_none()
            row_sub = row.stripe_subscription_id if row else None
    if not registered:
        outcome = "ignored"                                 # unknown or non-startup workspace
    elif kind == "checkout.session.completed":
        outcome = "processed" if plan is not None and plan.purchasable() else "ignored"
    elif kind in ("customer.subscription.updated", "customer.subscription.deleted", "invoice.payment_failed"):
        sub_id = obj.get("id") if kind.startswith("customer.subscription") else obj.get("subscription")
        # only an existing plan of THIS subscription changes; nothing is created from these events
        outcome = "processed" if row is not None and (not row_sub or not sub_id or sub_id == row_sub) else "ignored"
    else:
        outcome = "ignored"
    # idempotency: the unique event id decides whether this delivery is new (F06-NR-05)
    try:
        async with tenant_session(platform_tenant_id(), sessions) as pdb:
            pdb.add(BillingEvent(id=uuid.uuid4(), tenant_id=platform_tenant_id(), event_id=event["id"],
                                 event_type=kind[:64], subject_tenant_id=tenant if registered else None,
                                 outcome=outcome))
            await pdb.flush()
    except IntegrityError:
        return "duplicate"
    if outcome != "processed":
        return outcome
    async with tenant_session(tenant, sessions) as db:
        row = (await db.execute(select(TenantPlan).where(TenantPlan.tenant_id == tenant))).scalar_one_or_none()
        if row is None:                                     # only a purchasable checkout gets here without a row
            row = TenantPlan(id=uuid.uuid4(), tenant_id=tenant, plan="free", status="active", updated_by="stripe")
            db.add(row)
        before = (row.plan, row.status)
        if kind == "checkout.session.completed":
            row.plan, row.status = plan_key, "active"
            row.stripe_customer_id = (obj.get("customer") or None)
            if plan.mode == "subscription":
                row.stripe_subscription_id, row.valid_until = obj.get("subscription"), None
            else:
                row.valid_until = now + timedelta(days=plan.valid_days or 0)
        elif kind in ("customer.subscription.updated", "customer.subscription.deleted"):
            row.status = "canceled" if kind.endswith("deleted") else _SUB_STATUS.get(obj.get("status"), "past_due")
        elif kind == "invoice.payment_failed":
            row.status = "past_due"
        row.updated_by = "stripe"
        row.updated_at = now
        await db.flush()
        await write_audit_log(db, tenant, "stripe", "plan.changed", "tenant_plan", str(row.id),
                              metadata={"event_type": kind, "from": list(before), "to": [row.plan, row.status]})
    return "processed"
