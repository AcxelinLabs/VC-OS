"""ABAC (Attribute-Based Access Control) policy evaluation.

Role hierarchy and permission matrix:
  admin   — all actions on all resources
  partner — read / approve on memos, startups, portfolio
  analyst — create / read on startups; trigger diligence
  viewer  — read on approved content only (sensitivity != restricted)

``evaluate_abac`` is a pure function (no I/O) to keep it easily unit-testable.
"""

from __future__ import annotations

from typing import Any

from shared.utils.logging import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Permission matrix
# ---------------------------------------------------------------------------

# Mapping of role → set of (resource_type, action) pairs.
# ``"*"`` is a wildcard that matches any value.
_ROLE_PERMISSIONS: dict[str, list[tuple[str, str]]] = {
    "admin": [("*", "*")],
    "partner": [
        ("memo", "read"),
        ("memo", "approve"),
        ("startup", "read"),
        ("startup", "approve"),
        ("portfolio", "read"),
        ("portfolio", "approve"),
        ("diligence", "read"),
        ("report", "read"),
    ],
    "analyst": [
        ("startup", "create"),
        ("startup", "read"),
        ("startup", "update"),
        ("diligence", "trigger"),
        ("diligence", "read"),
        ("diligence", "create"),
        ("memo", "read"),
        ("report", "read"),
        ("report", "create"),
    ],
    "viewer": [
        ("memo", "read"),
        ("startup", "read"),
        ("portfolio", "read"),
        ("diligence", "read"),
        ("report", "read"),
    ],
}

# Resources that carry a "sensitivity" attribute — viewers are blocked from
# accessing them when context["sensitivity"] == "restricted".
_SENSITIVITY_RESTRICTED_ROLES = {"viewer"}


def _role_allows(role: str, resource: str, action: str) -> bool:
    """Return True if the given role explicitly permits (resource, action)."""
    permissions = _ROLE_PERMISSIONS.get(role, [])
    for allowed_resource, allowed_action in permissions:
        resource_match = allowed_resource == "*" or allowed_resource == resource
        action_match = allowed_action == "*" or allowed_action == action
        if resource_match and action_match:
            return True
    return False


def _check_sensitivity(
    roles: list[str],
    context: dict[str, Any],
) -> tuple[bool, str]:
    """Block restricted-sensitivity resources from low-privilege roles.

    Returns (True, "") when the check passes, (False, reason) when blocked.
    """
    if context.get("sensitivity") != "restricted":
        return True, ""

    # If the user has at least one elevated role, allow
    elevated = {"admin", "partner", "analyst"}
    if any(r in elevated for r in roles):
        return True, ""

    # Only has viewer (or no recognised roles)
    blocking_roles = [r for r in roles if r in _SENSITIVITY_RESTRICTED_ROLES]
    if blocking_roles or not any(r in elevated for r in roles):
        return False, "restricted content requires analyst, partner, or admin role"

    return True, ""


def evaluate_abac(
    roles: list[str],
    resource: str,
    action: str,
    context: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    """Evaluate whether a user with *roles* may perform *action* on *resource*.

    Parameters
    ----------
    roles:
        List of role strings from the JWT (e.g. ``["analyst", "viewer"]``).
    resource:
        The resource type being accessed (e.g. ``"startup"``, ``"memo"``).
    action:
        The action being performed (e.g. ``"read"``, ``"create"``, ``"approve"``).
    context:
        Optional attribute bag for ABAC evaluation (e.g. ``{"sensitivity": "restricted"}``).

    Returns
    -------
    (allowed: bool, reason: str)
        ``reason`` is empty on allow; contains a human-readable explanation on deny.
    """
    if context is None:
        context = {}

    resource = resource.lower()
    action = action.lower()

    # 1. Sensitivity gate (applied before role check)
    sensitivity_ok, sensitivity_reason = _check_sensitivity(roles, context)
    if not sensitivity_ok:
        logger.debug(
            "abac_denied_sensitivity",
            roles=roles,
            resource=resource,
            action=action,
        )
        return False, sensitivity_reason

    # 2. Role-permission check — any matching role is sufficient
    for role in roles:
        if _role_allows(role, resource, action):
            logger.debug(
                "abac_allowed",
                role=role,
                resource=resource,
                action=action,
            )
            return True, ""

    reason = (
        f"No role in {roles!r} grants '{action}' on '{resource}'"
    )
    logger.debug("abac_denied", roles=roles, resource=resource, action=action)
    return False, reason


def check_is_admin(roles: list[str]) -> bool:
    """Convenience helper — returns True when the user has the 'admin' role."""
    return "admin" in roles


def check_has_any_role(roles: list[str], *required_roles: str) -> bool:
    """Return True if the user has at least one of the required roles."""
    return any(r in roles for r in required_roles)
