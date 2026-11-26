"""Virus scanning of every uploaded document with ClamAV (owner decision 2026-11-23: all uploads,
VC-firm and founder workspaces).

Speaks clamd's own TCP protocol (``zINSTREAM``: 4-byte big-endian length-prefixed chunks, a zero-length
chunk ends the stream; reply ``stream: OK`` or ``stream: <signature> FOUND``). The scan runs BEFORE the
file is stored, parsed, indexed or sent to any model. Fail closed: if the scanner cannot give a clean
verdict (unreachable, timeout, size limit, unexpected reply) the upload is refused — nothing unscanned
is ever stored.

Configuration (``.env`` / compose): ``CLAMAV_HOST`` (required), ``CLAMAV_PORT`` (default 3310),
``CLAMAV_TIMEOUT_SECONDS`` (default 60). Logs and metrics carry the outcome only — never the file name
or content; the signature name is logged (it describes the malware, not the tenant's data).
"""

from __future__ import annotations

import asyncio
import os
import struct
from dataclasses import dataclass

from shared.utils.logging import get_logger

logger = get_logger(__name__)

CHUNK = 64 * 1024


class ScanUnavailable(RuntimeError):
    """No clean/infected verdict could be obtained: the upload must be refused (fail closed)."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"virus scan unavailable: {reason}")
        self.reason = reason            # short code: not_configured | unreachable | timeout | size_limit | bad_reply


class MalwareFound(RuntimeError):
    def __init__(self, signature: str) -> None:
        super().__init__("malware found")
        self.signature = signature


@dataclass(frozen=True)
class ScanResult:
    clean: bool
    signature: str | None = None


class ClamAV:
    def __init__(self, host: str | None = None, port: int | None = None, timeout: float | None = None) -> None:
        self.host = host if host is not None else os.getenv("CLAMAV_HOST", "")
        self.port = port if port is not None else int(os.getenv("CLAMAV_PORT") or "3310")
        self.timeout = timeout if timeout is not None else float(os.getenv("CLAMAV_TIMEOUT_SECONDS") or "60")

    async def scan(self, data: bytes) -> ScanResult:
        from shared.observability.metrics import ANTIVIRUS_SCANS_TOTAL

        try:
            result = await asyncio.wait_for(self._instream(data), timeout=self.timeout)
        except ScanUnavailable as exc:
            ANTIVIRUS_SCANS_TOTAL.labels(outcome="error").inc()
            logger.error("antivirus_scan_unavailable", reason=exc.reason)
            raise
        except asyncio.TimeoutError:
            ANTIVIRUS_SCANS_TOTAL.labels(outcome="error").inc()
            logger.error("antivirus_scan_unavailable", reason="timeout")
            raise ScanUnavailable("timeout") from None
        ANTIVIRUS_SCANS_TOTAL.labels(outcome="clean" if result.clean else "infected").inc()
        if not result.clean:
            logger.warning("antivirus_malware_found", signature=result.signature)
        return result

    async def _instream(self, data: bytes) -> ScanResult:
        if not self.host:
            raise ScanUnavailable("not_configured")
        try:
            reader, writer = await asyncio.open_connection(self.host, self.port)
        except OSError:
            raise ScanUnavailable("unreachable") from None
        try:
            try:
                writer.write(b"zINSTREAM\0")
                for i in range(0, len(data), CHUNK):
                    part = data[i:i + CHUNK]
                    writer.write(struct.pack("!L", len(part)) + part)
                    await writer.drain()
                writer.write(struct.pack("!L", 0))
                await writer.drain()
            except OSError:
                pass        # clamd closes the stream early (e.g. size limit) after sending its reply: read it
            try:
                raw = await reader.read(4096)
            except OSError:
                raise ScanUnavailable("unreachable") from None
            if not raw:
                raise ScanUnavailable("unreachable")
            reply = raw.rstrip(b"\0\n").decode("utf-8", "replace").strip()
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass
        return parse_reply(reply)


def parse_reply(reply: str) -> ScanResult:
    """clamd INSTREAM reply → verdict. Anything that is not an explicit OK or FOUND is not a verdict."""
    if reply == "stream: OK":
        return ScanResult(clean=True)
    if reply.startswith("stream: ") and reply.endswith(" FOUND"):
        return ScanResult(clean=False, signature=reply[len("stream: "):-len(" FOUND")].strip() or "unknown")
    if "size limit exceeded" in reply.lower():
        raise ScanUnavailable("size_limit")
    raise ScanUnavailable("bad_reply")
