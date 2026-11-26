"""Unit tests for RBAC behaviour via the shared ``require_roles`` dependency
and the ``check_has_any_role`` / ``check_is_admin`` helpers in app.core.permissions.

The ``require_roles`` function is a FastAPI dependency factory — we test its
inner ``_check`` coroutine directly by constructing a mock CurrentUser.
"""

from __future__ import annotations


import pytest
from fastapi import HTTPException

from shared.auth.middleware import CurrentUser, require_roles
from app.core.permissions import check_has_any_role, check_is_admin


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def _make_user(roles: list[str], tenant_id: str = "tenant-xyz") -> CurrentUser:
    return CurrentUser(
        sub="user-" + "-".join(roles),
        tenant_id=tenant_id,
        email="test@example.com",
        name="Test",
        roles=roles,
    )


async def _invoke_require_roles(required_roles: tuple[str, ...], user: CurrentUser) -> CurrentUser:
    """Invoke the inner _check coroutine produced by require_roles()."""
    # require_roles returns a FastAPI dependency; we call its inner function directly
    dependency_fn = require_roles(*required_roles)
    # The inner _check takes a CurrentUser; bypass FastAPI's Depends injection
    # by calling it directly.
    return await dependency_fn.__wrapped__(user) if hasattr(dependency_fn, "__wrapped__") else await _call_inner(dependency_fn, user)


async def _call_inner(dep_factory_result, user: CurrentUser) -> CurrentUser:
    """Extract and call the inner coroutine from require_roles."""
    # require_roles returns an async def _check(user) coroutine
    # We need to call it directly without FastAPI DI
    # Get the closure variable from the returned function
    # The returned function is an async function that expects (user: CurrentUser)
    # We call it by temporarily wrapping
    return await dep_factory_result(user)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestRBACRequireRoles:
    @pytest.mark.asyncio
    async def test_admin_role_passes_require_admin(self):
        """An admin user must pass the require_roles('admin') gate."""
        user = _make_user(["admin"])
        dep = require_roles("admin")
        # Call the inner _check directly — it expects a CurrentUser already resolved
        result = await dep(user)
        assert result.sub == user.sub

    @pytest.mark.asyncio
    async def test_analyst_blocked_from_partner_action(self):
        """An analyst user must be blocked when 'partner' role is required."""
        user = _make_user(["analyst"])
        dep = require_roles("partner")

        with pytest.raises(HTTPException) as exc_info:
            await dep(user)

        assert exc_info.value.status_code == 403
        assert "partner" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_viewer_blocked_from_analyst_action(self):
        """A viewer user must be blocked when 'analyst' role is required."""
        user = _make_user(["viewer"])
        dep = require_roles("analyst")

        with pytest.raises(HTTPException) as exc_info:
            await dep(user)

        assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_multiple_roles_any_matches(self):
        """require_roles lists alternatives: holding ANY one of them passes."""
        user = _make_user(["analyst"])
        dep = require_roles("analyst", "partner", "admin")
        result = await dep(user)
        assert result is user

    @pytest.mark.asyncio
    async def test_multiple_roles_none_held_blocks(self):
        """A user holding none of the listed roles is blocked."""
        user = _make_user(["viewer"])
        dep = require_roles("admin", "partner")

        with pytest.raises(HTTPException) as exc_info:
            await dep(user)

        assert exc_info.value.status_code == 403

    def test_require_roles_with_no_roles_is_a_programming_error(self):
        with pytest.raises(ValueError):
            require_roles()


class TestPermissionHelpers:
    def test_check_is_admin_true(self):
        assert check_is_admin(["admin"]) is True

    def test_check_is_admin_false(self):
        assert check_is_admin(["analyst", "viewer"]) is False

    def test_check_has_any_role_match(self):
        assert check_has_any_role(["analyst", "viewer"], "analyst", "partner") is True

    def test_check_has_any_role_no_match(self):
        assert check_has_any_role(["viewer"], "admin", "partner", "analyst") is False
