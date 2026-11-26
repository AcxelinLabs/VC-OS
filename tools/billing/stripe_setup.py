"""Create the founder plans' TEST-mode products and prices in the owner's Stripe account (F06; owner decision
2026-11-26) and print the .env lines. Idempotent: an existing VC-OS product/price (found by metadata) is reused.

Needs STRIPE_SECRET_KEY = sk_test_… (a live key is refused). Prints price ids only — never the key.
Run in the test container:
    ./tools/ci/run_tests_docker.ps1 -Script tools/billing/stripe_setup.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from shared.billing.plans import plans  # noqa: E402


def main() -> int:
    import stripe

    key = os.getenv("STRIPE_SECRET_KEY", "").strip()
    if not key.startswith("sk_test_"):
        print("STRIPE_SECRET_KEY must be a Stripe TEST key (sk_test_…); nothing was created.")
        return 2
    client = stripe.StripeClient(key)
    lines = []
    for plan_key, plan in plans().plans.items():
        if plan.mode == "free":
            continue
        found = client.v1.products.search(params={"query": f"metadata['vcos_plan']:'{plan_key}'"}).data
        product = found[0] if found else client.v1.products.create(params={
            "name": f"VC-OS {plan.title}", "metadata": {"vcos_plan": plan_key}})
        amount = int(round((plan.amount_usd or 0) * 100))
        recurring = plan.mode == "subscription"
        prices = client.v1.prices.list(params={"product": product.id, "active": True, "limit": 20}).data
        price = next((p for p in prices if p.unit_amount == amount and p.currency == "usd"
                      and bool(p.recurring) == recurring), None)
        if price is None:
            params = {"product": product.id, "unit_amount": amount, "currency": "usd",
                      "metadata": {"vcos_plan": plan_key}}
            if recurring:
                params["recurring"] = {"interval": "month"}
            price = client.v1.prices.create(params=params)
        lines.append(f"{plan.price_env}={price.id}")
        print(f"{plan_key}: product {product.id}, price {price.id} (${amount / 100:.2f}{' / month' if recurring else ' one-time'})")
    print("\nAdd to .env:\n" + "\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
