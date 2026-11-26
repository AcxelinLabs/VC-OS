"""Ingestion test setup.

Every ingestion scans the uploaded bytes with a REAL ClamAV (owner decision 2026-11-23; rule R-EV-08:
no fake scanner). ``VCOS_TEST_CLAMAV`` (host:port, tools/ci/test_stores.ps1 → 53310) points the service
at the test scanner. Without it, ingestion refuses every file (ScanUnavailable "not_configured") and the
tests that ingest FAIL — they are never skipped or simulated (R-EV-07).
"""

import os

import pytest


@pytest.fixture(autouse=True)
def _test_clamav(monkeypatch):
    target = os.getenv("VCOS_TEST_CLAMAV")
    if target:
        host, _, port = target.rpartition(":")
        monkeypatch.setenv("CLAMAV_HOST", host)
        monkeypatch.setenv("CLAMAV_PORT", port)
