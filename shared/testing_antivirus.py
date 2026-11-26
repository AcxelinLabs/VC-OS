"""Test helper for the virus scan (owner decision 2026-11-23).

The EICAR anti-virus test file is the industry-standard, harmless string every scanner reports as a
virus. It is assembled at run time from parts so no file in this repository contains it — otherwise the
developer's own anti-virus would quarantine the test sources.
"""

from __future__ import annotations

_PARTS = ("X5O!P%@AP[4\\PZX54(P^)7CC)7}$", "EICAR-STANDARD-", "ANTIVIRUS-TEST-", "FILE!$H+H*")


def eicar() -> bytes:
    return "".join(_PARTS).encode("ascii")
