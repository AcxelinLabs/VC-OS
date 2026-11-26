"""F01-T06: a real service process refuses to start as a superuser and starts as svc_portfolio.

Starts uvicorn as a subprocess (real lifespan, real Postgres). Needs VCOS_TEST_DATABASE_URL
(superuser URL) on a database provisioned by shared/tests/test_db_roles.py or
tools/db/setup_database.py with the test password below. Skipped otherwise.
"""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from sqlalchemy.engine import make_url

DB_URL = os.environ.get("VCOS_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")
SERVICE_DIR = Path(__file__).resolve().parents[2]
SVC_PASSWORD = "portfolio_test_only"  # matches shared/tests/test_db_roles.py SVC_PW


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start(database_url: str, port: int) -> subprocess.Popen:
    env = dict(os.environ, DATABASE_URL=database_url, OTEL_SDK_DISABLED="true",
               ANTHROPIC_API_KEY=os.environ.get("ANTHROPIC_API_KEY", "test-dummy-key-not-used"))
    return subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=SERVICE_DIR, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )


def test_refuses_to_start_as_superuser():
    proc = _start(DB_URL, _free_port())
    try:
        output, _ = proc.communicate(timeout=60)
    finally:
        proc.kill()
    assert proc.returncode != 0
    assert "PrivilegedDatabaseRole" in output and "SUPERUSER" in output
    assert "changeme" not in output  # no credentials in the failure output


def test_starts_and_serves_as_service_role():
    url = make_url(DB_URL).set(username="svc_portfolio", password=SVC_PASSWORD).render_as_string(hide_password=False)
    port = _free_port()
    proc = _start(url, port)
    try:
        deadline = time.time() + 60
        while time.time() < deadline:
            if proc.poll() is not None:
                pytest.fail(f"service exited: {proc.stdout.read()[-2000:]}")
            try:
                if httpx.get(f"http://127.0.0.1:{port}/health", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.5)
        else:
            pytest.fail("service did not become healthy")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
