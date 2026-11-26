"""F01-T14 finding 5: uploads may only be confirmed for keys under the caller's tenant prefix."""

import pytest

from app.core.s3_client import assert_key_owned_by, safe_filename, tenant_prefix


class TestAssertKeyOwnedBy:
    def test_own_key_is_accepted(self):
        assert_key_owned_by("tenants/fund-a/raw/1234/deck.pdf", "fund-a")

    @pytest.mark.parametrize(
        "key",
        [
            "tenants/fund-b/raw/1234/deck.pdf",          # another tenant
            "tenants/fund-ab/raw/1234/deck.pdf",         # prefix look-alike (fund-a vs fund-ab)
            "fund-a/raw/1234/deck.pdf",                  # missing tenants/ root
            "tenants/fund-a/../fund-b/raw/1/deck.pdf",   # traversal segment
            "tenants/fund-a//raw/1/deck.pdf",            # empty segment
            "",
        ],
    )
    def test_foreign_or_malformed_key_is_rejected(self, key):
        with pytest.raises(PermissionError):
            assert_key_owned_by(key, "fund-a")

    def test_prefix_ends_with_separator(self):
        # Guards the look-alike case: "tenants/fund-a/" never matches "tenants/fund-ab/..."
        assert tenant_prefix("fund-a") == "tenants/fund-a/"


class TestSafeFilename:
    @pytest.mark.parametrize(
        "raw, expected",
        [
            ("deck.pdf", "deck.pdf"),
            ("../../tenants/fund-b/x.pdf", "x.pdf"),
            ("C:\\Users\\me\\deck.pdf", "deck.pdf"),
            ("  model.xlsx  ", "model.xlsx"),
        ],
    )
    def test_reduces_to_single_segment(self, raw, expected):
        assert safe_filename(raw) == expected

    @pytest.mark.parametrize("raw", ["", "..", ".", "folder/", "   "])
    def test_rejects_empty_or_dot_names(self, raw):
        with pytest.raises(ValueError):
            safe_filename(raw)


def test_presigned_upload_url_uses_the_browser_reachable_endpoint(monkeypatch):
    """The browser uploads directly: the URL must be signed for the public endpoint, while the
    service itself keeps using the internal one (document upload UI, 2026-11-19)."""
    import app.core.s3_client as s3_module

    monkeypatch.setattr(s3_module, "_ENDPOINT_URL", "http://storage-internal:9000")
    monkeypatch.setattr(s3_module, "_PUBLIC_ENDPOINT_URL", "http://localhost:59000")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    client = s3_module.S3Client()
    url, key = client.generate_presigned_put("deck.pdf", "application/pdf", "fund-demo")
    assert url.startswith("http://localhost:59000/") and "X-Amz-Signature=" in url
    assert key.startswith("tenants/fund-demo/raw/") and key.endswith("/deck.pdf")
    assert client._client.meta.endpoint_url == "http://storage-internal:9000"
