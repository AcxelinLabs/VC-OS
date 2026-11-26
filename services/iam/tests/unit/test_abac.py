"""Unit tests for ABAC (Attribute-Based Access Control) policy evaluation.

Tests cover the ``evaluate_abac`` function in ``app.core.permissions``.
All tests are pure (no I/O) — evaluate_abac is a synchronous function.
"""

from __future__ import annotations


from app.core.permissions import evaluate_abac


class TestAdminPermissions:
    def test_admin_can_do_anything(self):
        """Admin role must be allowed for any resource/action combination."""
        cases = [
            ("startup", "delete"),
            ("memo", "approve"),
            ("portfolio", "create"),
            ("system", "purge"),
            ("billing", "charge"),
        ]
        for resource, action in cases:
            allowed, reason = evaluate_abac(["admin"], resource, action)
            assert allowed is True, f"admin should be allowed {action} on {resource}"
            assert reason == ""

    def test_admin_bypasses_sensitivity(self):
        """Admin must be allowed even when sensitivity=restricted."""
        allowed, reason = evaluate_abac(
            ["admin"], "memo", "read", context={"sensitivity": "restricted"}
        )
        assert allowed is True


class TestAnalystPermissions:
    def test_analyst_can_create_startup(self):
        allowed, reason = evaluate_abac(["analyst"], "startup", "create")
        assert allowed is True
        assert reason == ""

    def test_analyst_can_read_startup(self):
        allowed, reason = evaluate_abac(["analyst"], "startup", "read")
        assert allowed is True

    def test_analyst_can_trigger_diligence(self):
        allowed, reason = evaluate_abac(["analyst"], "diligence", "trigger")
        assert allowed is True

    def test_analyst_cannot_approve_memo(self):
        """Analysts don't have approve rights — only partner/admin do."""
        allowed, reason = evaluate_abac(["analyst"], "memo", "approve")
        assert allowed is False
        assert reason != ""

    def test_analyst_cannot_approve_startup(self):
        allowed, reason = evaluate_abac(["analyst"], "startup", "approve")
        assert allowed is False

    def test_analyst_cannot_delete_portfolio(self):
        allowed, reason = evaluate_abac(["analyst"], "portfolio", "delete")
        assert allowed is False


class TestViewerPermissions:
    def test_viewer_read_only_enforced(self):
        """Viewer is allowed to read approved resources but not create/update/delete."""
        read_cases = ["startup", "memo", "portfolio", "diligence"]
        for resource in read_cases:
            allowed, _ = evaluate_abac(["viewer"], resource, "read")
            assert allowed is True, f"viewer should be allowed to read {resource}"

    def test_viewer_blocked_from_create(self):
        allowed, reason = evaluate_abac(["viewer"], "startup", "create")
        assert allowed is False

    def test_viewer_blocked_from_approve(self):
        allowed, reason = evaluate_abac(["viewer"], "memo", "approve")
        assert allowed is False

    def test_viewer_blocked_from_trigger(self):
        allowed, reason = evaluate_abac(["viewer"], "diligence", "trigger")
        assert allowed is False

    def test_abac_sensitivity_restricted_blocks_viewer(self):
        """Viewer-only users must be denied access to restricted-sensitivity content."""
        allowed, reason = evaluate_abac(
            ["viewer"],
            "memo",
            "read",
            context={"sensitivity": "restricted"},
        )
        assert allowed is False
        assert "restricted" in reason.lower()

    def test_abac_sensitivity_normal_allows_viewer(self):
        """Non-restricted content should still be accessible to viewer."""
        allowed, reason = evaluate_abac(
            ["viewer"],
            "startup",
            "read",
            context={"sensitivity": "normal"},
        )
        assert allowed is True


class TestPartnerPermissions:
    def test_partner_can_read_memos(self):
        allowed, _ = evaluate_abac(["partner"], "memo", "read")
        assert allowed is True

    def test_partner_can_approve_memo(self):
        allowed, _ = evaluate_abac(["partner"], "memo", "approve")
        assert allowed is True

    def test_partner_can_approve_startup(self):
        allowed, _ = evaluate_abac(["partner"], "startup", "approve")
        assert allowed is True

    def test_partner_cannot_create_startup(self):
        """Partners can approve but not create startups."""
        allowed, reason = evaluate_abac(["partner"], "startup", "create")
        assert allowed is False

    def test_partner_sensitivity_restricted_allowed(self):
        """Partners have elevated privilege; restricted content should be accessible."""
        allowed, _ = evaluate_abac(
            ["partner"],
            "memo",
            "read",
            context={"sensitivity": "restricted"},
        )
        assert allowed is True


class TestMultiRolePermissions:
    def test_analyst_plus_partner_can_approve(self):
        """A user with both analyst and partner roles should be able to approve."""
        allowed, _ = evaluate_abac(["analyst", "partner"], "memo", "approve")
        assert allowed is True

    def test_viewer_plus_analyst_can_create(self):
        """viewer alone can't create, but analyst can — combined roles should allow."""
        allowed, _ = evaluate_abac(["viewer", "analyst"], "startup", "create")
        assert allowed is True

    def test_no_roles_denied(self):
        """Empty role list must deny everything."""
        allowed, reason = evaluate_abac([], "startup", "read")
        assert allowed is False

    def test_unknown_role_only_denied(self):
        """An unrecognised role not in the permission matrix must deny."""
        allowed, reason = evaluate_abac(["super_villain"], "startup", "delete")
        assert allowed is False


class TestCaseInsensitivity:
    def test_resource_case_normalised(self):
        """Resource and action strings should be normalised to lowercase."""
        allowed, _ = evaluate_abac(["analyst"], "Startup", "Create")
        assert allowed is True

    def test_action_uppercase_normalised(self):
        allowed, _ = evaluate_abac(["viewer"], "STARTUP", "READ")
        assert allowed is True
