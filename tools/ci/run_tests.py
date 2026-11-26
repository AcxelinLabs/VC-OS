"""Run the VC-OS verification suite exactly as CI does (specs SYS-T01, F01-T13).

Steps: lint gate (ruff, pyflakes + syntax) → pytest for shared/ and all 13 services.
Each suite runs in its own process from its own directory (each service has its own
``app`` package). Prints one line per suite and a total; exits non-zero on any failure.

``--resume`` reuses the recorded result of every suite that passed cleanly and whose code (its own
directory, shared/, config/) has not changed since; such suites are printed as "reused". Use it
after an interrupted run (owner note 2026-11-22: a laptop hibernation stopped a run midway).

``--strict`` additionally fails if ANY test was skipped — the tenancy, Kafka and store
suites skip themselves when their backing service is not configured, and a CI run must
never pass because they silently did not run.

Environment used by the integration suites (set by .github/workflows/ci.yml):
  VCOS_TEST_DATABASE_URL, VCOS_TEST_KAFKA_BOOTSTRAP, VCOS_TEST_QDRANT, VCOS_TEST_NEO4J,
  VCOS_TEST_NEO4J_PASSWORD, VCOS_TEST_REDIS, VCOS_LIVE_TESTS=1 and real ANTHROPIC_API_KEY /
  TAVILY_API_KEY (live tests, rules R-EV-07/08).

Paid-API pause (owner decision 2026-11-19): with ``VCOS_PAID_API_PAUSED=1`` the tests that call a
PAID API (Anthropic, Tavily — marked with ``shared.testing_live.require_paid_api``) are skipped
with the reason "PAID-API PAUSED ...", pointing at the baseline record ``evals/live_baseline.json``
of their last real run. ``--strict`` accepts ONLY those skips, and only while a baseline record
exists; they are reported as "paused", never as passed. Before deployment run without the flag
(every live test runs again) and refresh the baseline record.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Per-suite results of the last run (local, gitignored): lets ``--resume`` continue after an
# interruption (e.g. the laptop hibernated) without re-running suites that already passed.
STATE = ROOT / "tools" / "ci" / ".last_run.json"
PAUSED_REASON = "PAID-API PAUSED"
BASELINE = ROOT / "evals" / "live_baseline.json"
SUMMARY = re.compile(r"^(?:=+ )?(?P<body>\d+ (?:passed|failed|errors?|skipped|deselected|warnings?)\b.*?) in [\d.]+s", re.M)


def _counts(output: str) -> dict[str, int]:
    match = None
    for match in SUMMARY.finditer(output):
        pass
    counts = {"passed": 0, "failed": 0, "error": 0, "skipped": 0, "paused": 0}
    if match:
        for n, word in re.findall(r"(\d+) (passed|failed|errors?|skipped)", match.group("body")):
            counts["error" if word.startswith("error") else word] += int(n)
    # "-rs" lines: "SKIPPED [3] path:line: reason" — paused paid-API tests are counted apart
    for n, reason in re.findall(r"^SKIPPED \[(\d+)\] [^\n]*?: ([^\n]*)$", output, re.M):
        if reason.startswith(PAUSED_REASON):
            counts["paused"] += int(n)
            counts["skipped"] -= int(n)
    return counts


def lint() -> bool:
    result = subprocess.run([sys.executable, "-m", "ruff", "check", "shared", "services",
                             "--select", "E9,F", "--output-format", "concise"],
                            cwd=ROOT, capture_output=True, text=True)
    print(f"lint (ruff E9,F): {'ok' if result.returncode == 0 else 'FAILED'}")
    if result.returncode != 0:
        print(result.stdout[-4000:])
    return result.returncode == 0


def run_suite(directory: Path) -> dict[str, int]:
    result = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider",
                             "--tb=short", "-rs"], cwd=directory, capture_output=True, text=True)
    output = result.stdout + result.stderr
    counts = _counts(output)
    if result.returncode not in (0, 5) and not (counts["failed"] or counts["error"]):
        counts["error"] = 1  # crashed before reporting
    label = directory.relative_to(ROOT).as_posix()
    print(f"{label}: " + ", ".join(f"{v} {k}" for k, v in counts.items() if v) + f" (exit {result.returncode})")
    if counts["failed"] or counts["error"]:
        print("\n".join(line for line in output.splitlines() if line.startswith(("FAILED", "ERROR", "E  ")))[-6000:])
    if counts["skipped"]:
        print("\n".join(line for line in output.splitlines()
                        if line.startswith("SKIPPED") and PAUSED_REASON not in line)[-3000:])
    return counts


def _fingerprint(directory: Path) -> str:
    """Hash of the code a suite depends on: its own directory, shared/ and config/ (not caches)."""
    digest = hashlib.sha256()
    for base in sorted({directory, ROOT / "shared", ROOT / "config"}):
        for path in sorted(base.rglob("*")):
            if path.is_file() and not any(p in path.parts for p in ("__pycache__", ".pytest_cache", "node_modules")):
                digest.update(path.relative_to(ROOT).as_posix().encode())
                digest.update(path.read_bytes())
    return digest.hexdigest()


def _load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_state(state: dict) -> None:
    STATE.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict", action="store_true", help="fail if any test is skipped")
    parser.add_argument("--no-lint", action="store_true")
    parser.add_argument("--resume", action="store_true",
                        help="reuse the recorded result of suites that passed cleanly since their code last changed "
                             "(e.g. after an interrupted run); every other suite runs again")
    args = parser.parse_args()

    ok = True if args.no_lint else lint()
    total = {"passed": 0, "failed": 0, "error": 0, "skipped": 0, "paused": 0}
    suites = [ROOT / "shared"] + sorted(p for p in (ROOT / "services").iterdir() if (p / "tests").is_dir())
    state = _load_state()
    for directory in suites:
        label = directory.relative_to(ROOT).as_posix()
        fingerprint = _fingerprint(directory)
        previous = state.get(label, {})
        clean = lambda c: not (c["failed"] or c["error"] or (args.strict and c["skipped"]))  # noqa: E731
        if args.resume and previous.get("fingerprint") == fingerprint and clean(previous["counts"]):
            counts = previous["counts"]
            print(f"{label}: reused result of {previous['finished_at']} (code unchanged): "
                  + ", ".join(f"{v} {k}" for k, v in counts.items() if v))
        else:
            counts = run_suite(directory)
            state[label] = {"fingerprint": fingerprint, "counts": counts,
                            "finished_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")}
            _save_state(state)                         # saved after EVERY suite: an interruption loses one suite at most
        for key, value in counts.items():
            total[key] += value
    print("TOTAL: " + ", ".join(f"{v} {k}" for k, v in total.items()))
    if total["failed"] or total["error"]:
        ok = False
    if args.strict and total["skipped"]:
        print("STRICT: skipped tests are not allowed in this run")
        ok = False
    if total["paused"]:
        if not BASELINE.exists():
            print("STRICT: paid-API tests are paused but evals/live_baseline.json (their last real run) is missing")
            ok = False
        else:
            print(f"PAUSED: {total['paused']} paid-API tests did not run (owner decision 2026-11-19); "
                  f"last real run recorded in {BASELINE.relative_to(ROOT).as_posix()} — run without "
                  "VCOS_PAID_API_PAUSED before deployment")
    print("RESULT: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
