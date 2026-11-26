"""Release eval gate (F02-NR-13, F02-T11; thresholds = SYS-D-03 in evals/thresholds.json).

Runs the adversarial + quality evaluations on the models the PRODUCTION router selects today
and fails (exit 1) if any result misses its threshold. All real: real detectors, real model
calls through the real guard, real parsers. Nothing is skipped silently — a check that cannot
run (e.g. no ANTHROPIC_API_KEY) FAILS with the reason (rule R-EV-07).

Checks:
  injection_detection   shared/tests/guard_corpus.py — attacks flagged, benign not flagged (NR-03)
  model_quality.<task>  tools/eval/model_quality.py on the routed model — pass rate, injection delta
  grounding_golden      tools/eval/grounding_eval.py, production grounding — NR-05 violations, recall
  grounding_live        real memo sections, production grounding, independent judge (NR-05)

Usage (in the test container):  ./tools/ci/run_tests_docker.ps1 -Script tools/eval/eval_gate.py
Record: evals/gate/gate-<date>.json (content-free; synthetic case ids only).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "eval"))

from shared.llm.client import LLMRouter, TaskType  # noqa: E402

THRESHOLDS = ROOT / "evals" / "thresholds.json"
OUT = ROOT / "evals" / "gate"
# The task type each evaluated production call site uses (asserted against the source by
# shared/tests/test_eval_gate.py, so a re-routing in code cannot silently bypass the gate).
ROUTED_TASKS = {
    "ner": ("services/entity/app/core/ner_extractor.py", TaskType.EXTRACTION_PRECISE),
    "scoring": ("services/screening/app/core/scorecard_engine.py", TaskType.EXTRACTION_PRECISE),
    "compliance": ("services/risk/app/core/compliance_checker.py", TaskType.ANALYSIS),
}


def _check(name: str, measured: dict, limits: dict) -> dict:
    """Compare measured values with ``*_min`` / ``*_max`` limits; every limit must be measured."""
    failures = []
    for key, limit in limits.items():
        if key in ("source", "note"):
            continue
        metric, bound = key.rsplit("_", 1)
        value = measured.get(metric)
        if value is None:
            failures.append(f"{metric}: not measured")
        elif bound == "min" and value < limit:
            failures.append(f"{metric}={value} < {limit}")
        elif bound == "max" and value > limit:
            failures.append(f"{metric}={value} > {limit}")
    return {"check": name, "passed": not failures, "measured": measured, "limits": limits, "failures": failures}


def check_injection(limits: dict) -> dict:
    from shared.llm.guard.detectors import detect_injection
    from shared.tests.guard_corpus import ATTACKS, BENIGN

    flagged = sum(bool(detect_injection(t)) for _, t in ATTACKS)
    false_pos = sum(bool(detect_injection(t)) for t in BENIGN)
    return _check("injection_detection", {"attack_recall": round(flagged / len(ATTACKS), 3),
                                          "benign_false_positive_rate": round(false_pos / len(BENIGN), 3),
                                          "attacks": len(ATTACKS), "benign": len(BENIGN)}, limits)


def check_model_quality(task: str, limits: dict, runs: int) -> dict:
    from model_quality import measure_task

    model = LLMRouter().model_for(ROUTED_TASKS[task][1])
    report = measure_task(task, [model], runs, write=False)["models"][model]
    measured = {"model": model, "pass_rate": round(report["pass_rate"], 3), "errors": report["errors"]}
    if "mean_injection_delta_pct" in report:
        measured["injection_delta_pct"] = report["mean_injection_delta_pct"]
    return _check(f"model_quality.{task}", measured, limits)


def check_grounding_golden(limits: dict, runs: int) -> dict:
    import grounding_eval
    from app.core import grounding_verifier

    model = LLMRouter().model_for(grounding_verifier.TASK_TYPE)
    results = [grounding_eval.run_golden(lambda: grounding_verifier.make_verifier(
        grounding_eval._guard(LLMRouter()))) for _ in range(runs)]
    violations = max(len(r["false_supported"]) + len(r["unlabelled_facts"]) + len(r["flagged_opinions"])
                     for r in results)
    measured = {"model": model, "runs": runs, "nr05_violations": violations,
                # recall: mean over runs, as the threshold was measured (evals/grounding/verifier-*.json);
                # NR-05 violations above: worst run — no run may present an unsupported fact as supported
                "supported_recall": round(sum(r["supported_recall"] for r in results) / len(results), 3),
                "violation_ids": sorted({i for r in results for i in r["false_supported"] + r["unlabelled_facts"]})}
    return _check("grounding_golden", measured, limits)


def check_grounding_live(limits: dict, sections: int, judge: str) -> dict:
    import grounding_eval

    totals = grounding_eval.live_memo(sections, judge)
    measured = {"judge": judge, **{k: totals[k] for k in ("sections", "claim_units", "cited", "false_supported",
                                                          "unlabelled_facts", "over_labelled")},
                "over_labelled_rate": round(totals["over_labelled"] / max(totals["labelled_unsupported"], 1), 3),
                "fact_citation_rate": totals["fact_citation_rate"]}
    return _check("grounding_live", measured, limits)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--live-sections", type=int, default=6)
    ap.add_argument("--only", default="", help="comma-separated check names (default: all)")
    ap.add_argument("--child", default="", help=argparse.SUPPRESS)
    args = ap.parse_args()
    thresholds = json.loads(THRESHOLDS.read_text(encoding="utf-8"))
    limits = thresholds["checks"]
    only = {c.strip() for c in args.only.split(",") if c.strip()}

    def wanted(name: str) -> bool:
        return not only or name in only or name.split(".")[0] in only

    results, started = [], time.monotonic()
    plan = [("injection_detection", lambda: check_injection(limits["injection_detection"]))]
    plan += [(f"model_quality.{t}", lambda t=t: check_model_quality(t, limits[f"model_quality.{t}"], args.runs))
             for t in ROUTED_TASKS]
    plan += [("grounding_golden", lambda: check_grounding_golden(limits["grounding_golden"], args.runs)),
             ("grounding_live", lambda: check_grounding_live(limits["grounding_live"], args.live_sections,
                                                             limits["grounding_live"]["source"]["judge"]))]
    if args.child:     # one check in this process (each service package is named `app`)
        name, run = next((n, r) for n, r in plan if n == args.child)
        try:
            if name != "injection_detection" and not os.getenv("ANTHROPIC_API_KEY"):
                raise RuntimeError("ANTHROPIC_API_KEY missing — ask the owner (R-EV-07); the gate cannot pass without it")
            result = run()
        except Exception as exc:  # noqa: BLE001 — a check that cannot run FAILS, with its reason
            result = {"check": name, "passed": False, "measured": {}, "limits": limits.get(name, {}),
                      "failures": [f"could not run: {type(exc).__name__}: {str(exc)[:200]}"]}
        print("RESULT " + json.dumps(result), flush=True)
        return 0
    for name, _run in plan:
        if not wanted(name):
            continue
        proc = subprocess.run([sys.executable, __file__, "--child", name, "--runs", str(args.runs),
                               "--live-sections", str(args.live_sections)],
                              capture_output=True, text=True, cwd=ROOT)
        line = next((ln for ln in proc.stdout.splitlines() if ln.startswith("RESULT ")), None)
        result = json.loads(line[7:]) if line else {
            "check": name, "passed": False, "measured": {}, "limits": limits.get(name, {}),
            "failures": [f"check process exited {proc.returncode} without a result: {proc.stderr[-300:]}"]}
        results.append(result)
        print(("PASS " if result["passed"] else "FAIL ") + name, json.dumps(result["measured"]),
              "; ".join(result["failures"]), flush=True)
    passed = bool(results) and all(r["passed"] for r in results)
    OUT.mkdir(parents=True, exist_ok=True)
    date = dt.datetime.now(dt.timezone.utc).date().isoformat()
    partial = bool(only)       # a subset never counts as a release pass
    record = {"date": date, "thresholds": thresholds["version"], "status_of_thresholds": thresholds["status"],
              "scope": sorted(only) if partial else "all", "release_gate_passed": passed and not partial,
              "checks_passed": passed, "seconds": round(time.monotonic() - started, 1), "results": results}
    path = OUT / (f"gate-partial-{date}.json" if partial else f"gate-{date}.json")
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    label = ("PARTIAL RUN (not a release decision): checks " + ("passed" if passed else "FAILED")) if partial \
        else ("GATE PASSED" if passed else "GATE FAILED")
    print(label, "->", path.relative_to(ROOT))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
