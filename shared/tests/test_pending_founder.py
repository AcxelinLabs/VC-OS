"""F04-NR-11: a workspace-less token is accepted ONLY for onboarding, from the startup client, with a
verified e-mail — and rejected by every ordinary route."""

import pytest

from shared.auth.jwt_policy import TokenRejected, claims_to_pending_founder, claims_to_user

BASE = {"sub": "u-1", "azp": "vc-os-startup", "email_verified": True, "email": "f@example.com"}


def test_verified_founder_from_the_startup_client_may_onboard():
    founder = claims_to_pending_founder(BASE)
    assert (founder.sub, founder.email) == ("u-1", "f@example.com")


@pytest.mark.parametrize("change, reason", [
    ({"azp": "vc-os-frontend"}, "onboarding_wrong_client"),
    ({"email_verified": False}, "email_not_verified"),
    ({"email_verified": "true"}, "email_not_verified"),          # must be the boolean true
    ({"tenant_id": "startup-sandbox:abc"}, "already_has_workspace"),
    ({"tenant_id": "fund-demo"}, "already_has_workspace"),
    ({"sub": ""}, "missing_sub"),
])
def test_everything_else_is_refused(change, reason):
    with pytest.raises(TokenRejected) as err:
        claims_to_pending_founder({**BASE, **change})
    assert err.value.reason == reason


def test_ordinary_routes_reject_a_workspace_less_token():
    with pytest.raises(TokenRejected) as err:
        claims_to_user(BASE)
    assert err.value.reason == "missing_tenant"


def test_a_startup_token_must_carry_a_startup_workspace_and_vice_versa():
    with pytest.raises(TokenRejected):
        claims_to_user({**BASE, "tenant_id": "fund-demo"})                     # startup client, VC tenant
    with pytest.raises(TokenRejected):
        claims_to_user({**BASE, "azp": "vc-os-frontend", "tenant_id": "startup-sandbox:abc"})
    user = claims_to_user({**BASE, "tenant_id": "startup-sandbox:abc"})
    assert user.tenant_class == "startup"
