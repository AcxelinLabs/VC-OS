"""Unit tests for Deduplicator (hash computation only — no DB calls)."""
from __future__ import annotations

import hashlib

from app.core.deduplicator import Deduplicator


class TestDeduplicator:
    def _get_deduplicator(self) -> Deduplicator:
        return Deduplicator()

    def test_same_bytes_produce_same_hash(self):
        dedup = self._get_deduplicator()
        data = b"Hello, this is the document content."
        h1 = dedup.compute_hash(data)
        h2 = dedup.compute_hash(data)
        assert h1 == h2

    def test_different_bytes_produce_different_hash(self):
        dedup = self._get_deduplicator()
        h1 = dedup.compute_hash(b"Document version 1")
        h2 = dedup.compute_hash(b"Document version 2")
        assert h1 != h2

    def test_empty_bytes_handled(self):
        dedup = self._get_deduplicator()
        h = dedup.compute_hash(b"")
        # SHA-256 of empty bytes is a well-known constant
        expected = hashlib.sha256(b"").hexdigest()
        assert h == expected
        assert len(h) == 64  # hex SHA-256 is always 64 chars

    def test_hash_is_hex_string(self):
        dedup = self._get_deduplicator()
        h = dedup.compute_hash(b"some content")
        assert isinstance(h, str)
        assert all(c in "0123456789abcdef" for c in h)

    def test_hash_length_is_64(self):
        dedup = self._get_deduplicator()
        h = dedup.compute_hash(b"arbitrary data")
        assert len(h) == 64

    def test_large_bytes_handled(self):
        dedup = self._get_deduplicator()
        data = b"x" * (1024 * 1024)  # 1 MB
        h = dedup.compute_hash(data)
        assert len(h) == 64

    def test_hash_is_sha256(self):
        dedup = self._get_deduplicator()
        data = b"known input"
        expected = hashlib.sha256(data).hexdigest()
        assert dedup.compute_hash(data) == expected
