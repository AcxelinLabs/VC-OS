# F06 Quota and Billing Hook — Design

**Status:** v0.2 (2026-11-26) · supersedes Draft v0.1. Owner decisions 2026-11-26: **Stripe in TEST mode** (owner adds `STRIPE_SECRET_KEY`; a setup script creates the test products/prices and prints their ids; webhooks via `stripe listen` → `STRIPE_WEBHOOK_SECRET`); **one generated F05 feedback memo = one review**, counted over a **rolling 30 days** (uploads do not count; a refused or failed generation releases its unit); **plan limits configurable**, numbers set by the owner before launch (Free = 3 per 30 days from Slide 14; Pro/Launch limits unset until the owner sets them — an unset plan cannot be bought).

## 1. Flow
```
Founder ── Feedback ▸ "Get improvement feedback"
  memo service ── POST iam /v1/quota/reserve {action: improvement_memo} (founder's token)
     iam: per-tenant row lock; used = committed + pending reservations in the last 30 days;
          used >= limit(plan) → 402 {code: quota_exhausted, resets_at}; else a pending reservation (15 min expiry)
  memo generates ── success → POST /v1/quota/{id}/commit ; refusal/failure → POST /v1/quota/{id}/release
Founder ── Plan page ▸ Upgrade ── POST iam /v1/billing/checkout {plan} → Stripe-hosted Checkout URL (no card data in VC-OS)
Stripe ── POST iam /v1/billing/webhook (signature verified, event id stored once) → tenant plan updated + audit
```

## 2. Components
| Component | Design |
|---|---|
| Plans | `config/plans.yaml`: plan → limits per action (window 30 days), Stripe price env name, mode (subscription / one-time with validity days). Validated at start-up. Free = 3 `improvement_memo`. Pro/Launch: limits `null` until set by the owner (not purchasable). |
| Tenant plan | `platform_tenants.plan` (existing, platform-owned) stays the registry label; new IAM table `tenant_plans` (tenant-owned, RLS): plan, status, valid_until, stripe_customer_id, stripe_subscription_id, updated_by. Missing row → Free. |
| Reservations | IAM table `quota_reservations` (RLS): tenant, action, status pending/committed/released, created_at, expires_at. Reservation under `pg_advisory_xact_lock(tenant)` so parallel requests cannot over-spend (NR-02). Expired pending rows do not count. |
| API | `GET /v1/quota` (plan, used, limit, resets_at), `POST /v1/quota/reserve`, `POST /v1/quota/{id}/commit`, `POST /v1/quota/{id}/release`, `GET /v1/billing/plans`, `POST /v1/billing/checkout`, `POST /v1/billing/webhook` (no auth; Stripe signature). Startup workspaces only for quota/checkout. Tenant always from the token (NR-08). |
| Stripe | `stripe` Python SDK, test mode enforced (`sk_test_` required; a live key is refused). Webhook events: `checkout.session.completed`, `customer.subscription.updated/deleted`, `invoice.payment_failed`. Event ids stored in `billing_events` (platform-owned) for idempotency. Setup script `tools/billing/stripe_setup.py`. |
| Plan tier to F19 | `GuardContext.plan` from `tenant_plans` → routing rules may require a plan (F04-T04 / NR-04). |
| UI | `/startup/plan`: current plan, used/limit, reset date, upgrade buttons (hosted checkout), states; Feedback page shows remaining reviews and the 402 message. |
| Observability | `vcos_quota_decisions_total{action,outcome}`, `vcos_billing_webhooks_total{type,outcome}`; alert on webhook signature failures / processing errors. |

**Threats:** races (advisory lock), replayed webhooks (event id unique), spoofed webhooks (signature), client tampering (server-side tenant + plan only), card data (hosted checkout only, no card fields anywhere), live key misuse (refused).
