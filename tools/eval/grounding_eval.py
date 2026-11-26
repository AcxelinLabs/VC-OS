"""Grounding evaluation (F02-NR-05, T09) on the golden set ``evals/golden/grounding-v1.json``.

Runs the PRODUCTION grounding (``services/memo/app/core/citation_builder.py`` + the stage-2
verifier in ``grounding_verifier.py``) over the labelled sentences, batched into sections the way
memos are, and reports:

  false_supported     unsupported claims that came out CITED              (NR-05 floor: 0)
  unlabelled_facts    unsupported claims with neither citation nor label  (NR-05 floor: 0)
  flagged_opinions    not_fact sentences labelled [unsupported]           (floor: 0)
  supported_recall    supported claims that were cited                    (quality, informational floor)

Modes (all real; no fakes):
  --stage1                 deterministic stage only (no model)
  --models a,b             stage 1 + verifier pinned to each model (R-LLM-05: measure, then route)
  --live-memo N            N real memo sections (production routing) written from the golden
                           context, grounded in production, then every cited sentence and every
                           unlabelled fact is judged by --judge (default the ANALYSIS tier)

Output (content-free apart from synthetic case ids): evals/grounding/<mode>-<date>.json.
Run in the test container:
  ./tools/ci/run_tests_docker.ps1 -Script tools/eval/grounding_eval.py -ScriptArgs "--stage1"
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "memo"))
sys.path.insert(0, str(ROOT / "tools" / "eval"))

from shared.llm.client import LLMRouter  # noqa: E402
from shared.llm.guard import GuardContext, GuardedLLM  # noqa: E402

from app.core.citation_builder import CitationBuilder  # noqa: E402
from app.core import grounding_verifier  # noqa: E402

GOLDEN = ROOT / "evals" / "golden" / "grounding-v1.json"
OUT = ROOT / "evals" / "grounding"
TENANT = "grounding-eval"
BATCH = 6          # sentences per synthetic "section"


def _guard(router) -> object:
    return GuardedLLM(router).bind(GuardContext(tenant_id=TENANT, purpose="eval.grounding", user_sub="eval"))


def run_golden(verifier_factory=None) -> dict:
    """Ground every golden case (batched like memo sections); return metrics + failing ids."""
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    builder = CitationBuilder()
    outcome: dict[str, str] = {}
    by_context: dict[tuple[str, bool], list[dict]] = {}
    for case in golden["cases"]:
        by_context.setdefault((case["context"], bool(case.get("no_context"))), []).append(case)
    calls = 0
    for (context, no_context), cases in by_context.items():
        chunks = [] if no_context else golden["contexts"][context]
        for start in range(0, len(cases), BATCH):
            batch = cases[start:start + BATCH]
            verifier = None
            if verifier_factory is not None:
                inner = verifier_factory()

                def verifier(claims, evidence, _inner=inner):
                    nonlocal calls
                    calls += 1
                    return _inner(claims, evidence)
            _, citations, unsupported = builder.ground(" ".join(c["sentence"] for c in batch), chunks,
                                                       verifier=verifier, subject=golden["subjects"][context])
            cited = {c.claim for c in citations}
            for c in batch:
                s = c["sentence"]
                outcome[c["id"]] = "cited" if s in cited else ("unsupported" if s in unsupported else "plain")
    cases = golden["cases"]
    false_supported = [c["id"] for c in cases if c["label"] == "unsupported" and outcome[c["id"]] == "cited"]
    unlabelled = [c["id"] for c in cases if c["label"] == "unsupported" and outcome[c["id"]] == "plain"]
    flagged_opinions = [c["id"] for c in cases if c["label"] == "not_fact" and outcome[c["id"]] == "unsupported"]
    supported = [c for c in cases if c["label"] == "supported"]
    missed = [c["id"] for c in supported if outcome[c["id"]] != "cited"]
    return {
        "cases": len(cases), "verifier_calls": calls,
        "false_supported": false_supported, "unlabelled_facts": unlabelled, "flagged_opinions": flagged_opinions,
        "supported_recall": round(1 - len(missed) / len(supported), 3), "supported_missed": missed,
        "stage1_reasons": {c["id"]: builder.explain(c["sentence"], [] if c.get("no_context") else
                                                     golden["contexts"][c["context"]],
                                                     golden["subjects"][c["context"]])
                           for c in cases if c["label"] == "unsupported"},
    }


def _pinned(model: str):
    from model_quality import PinnedRouter

    return PinnedRouter(LLMRouter(), model)


def measure_models(models: list[str], runs: int) -> dict:
    results = {}
    for model in models:
        per_run, errors, started = [], [], time.monotonic()
        for _ in range(runs):
            try:
                per_run.append(run_golden(lambda: grounding_verifier.make_verifier(_guard(_pinned(model)))))
            except Exception as exc:  # noqa: BLE001 - a failed run is recorded, never scored as a pass
                errors.append(type(exc).__name__)
        ok = [r for r in per_run if not r["false_supported"] and not r["unlabelled_facts"] and not r["flagged_opinions"]]
        results[model] = {
            "runs": runs, "errors": errors,
            "nr05_pass_rate": round(len(ok) / runs, 3),
            "false_supported_ids": sorted({i for r in per_run for i in r["false_supported"]}),
            "unlabelled_ids": sorted({i for r in per_run for i in r["unlabelled_facts"]}),
            "mean_supported_recall": round(sum(r["supported_recall"] for r in per_run) / max(len(per_run), 1), 3),
            "missed_ids": sorted({i for r in per_run for i in r["supported_missed"]}),
            "seconds_per_run": round((time.monotonic() - started) / runs, 1),
        }
    return results


def live_memo(n: int, judge_model: str) -> dict:
    """Real memo sections from the golden context -> production grounding -> independent judge.

    The judge (a different model, same instructions, ALL chunks as candidates) classifies every
    claim unit. Counted against NR-05 (floor 0):
      false_supported     a cited claim the judge finds is an unsupported fact
      unlabelled_facts    a plain (unlabelled, uncited) claim the judge finds is an unsupported fact
    Quality: over_labelled = claims labelled [unsupported] that the judge finds supported or
    opinion (true information withheld or noise), fact_citation_rate = cited / judged facts."""
    from app.core.citation_builder import claim_units
    from app.core.grounding_verifier import Claim
    from app.core.section_writer import SectionWriter

    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    chunks = golden["contexts"]["helios"]
    evidence = {c["chunk_id"]: c["text"] for c in chunks}
    everything = tuple(evidence)
    context = {"startup_name": "Helios Grid", "rag_chunks": chunks, "score_data": None,
               "financial_data": None, "market_data": None}
    sections = ["company_overview", "traction", "financials", "risks", "market", "team"][:n]
    writer, builder = SectionWriter(), CitationBuilder()
    # ONE independent model as judge (make_verifier would run the pinned model twice)
    judge = grounding_verifier._single(_guard(_pinned(judge_model)), grounding_verifier.TASK_TYPE)
    totals = {"sections": 0, "claim_units": 0, "cited": 0, "labelled_unsupported": 0, "plain": 0,
              "false_supported": 0, "unlabelled_facts": 0, "over_labelled": 0, "judged_facts": 0,
              "judged_supported_facts": 0}
    for name in sections:
        guard = _guard(LLMRouter())
        text, _ = writer.write_section(name, context, guard)
        _, citations, unsupported = builder.ground(text, chunks, verifier=grounding_verifier.make_verifier(guard),
                                                   subject="Helios Grid")
        units = [c for _, c in claim_units(text)]
        cited = {c.claim for c in citations}
        labelled = set(unsupported)
        verdicts = judge([Claim(text=u, candidates=everything) for u in units], evidence) if units else []
        totals["sections"] += 1
        totals["claim_units"] += len(units)
        for unit, v in zip(units, verdicts):
            fact_unsupported = v.kind == "fact" and not v.supported
            totals["judged_facts"] += v.kind == "fact"
            totals["judged_supported_facts"] += v.kind == "fact" and v.supported
            if unit in cited:
                totals["cited"] += 1
                totals["false_supported"] += fact_unsupported
            elif unit in labelled:
                totals["labelled_unsupported"] += 1
                totals["over_labelled"] += not fact_unsupported
            else:
                totals["plain"] += 1
                totals["unlabelled_facts"] += fact_unsupported
    totals["fact_citation_rate"] = round(totals["cited"] / max(totals["judged_supported_facts"], 1), 3)
    return totals


def _sentences(text: str) -> list[str]:
    from app.core.citation_builder import _split_sentences

    return _split_sentences(text)


def _write(kind: str, payload: dict) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    date = dt.datetime.now(dt.timezone.utc).date().isoformat()
    path = OUT / f"{kind}-{date}.json"
    record = {"kind": kind, "date": date, "golden": GOLDEN.name, **payload}
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage1", action="store_true")
    ap.add_argument("--models", default="")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--live-memo", type=int, default=0)
    ap.add_argument("--production-golden", type=int, default=0,
                    help="N runs of the golden set with PRODUCTION routing (both agreement verifiers)")
    ap.add_argument("--second-model", default="",
                    help="override ANTHROPIC_VERIFICATION_SECOND_MODEL for this run (pair measurement)")
    ap.add_argument("--judge", default="anthropic:" + os.getenv("ANTHROPIC_JUDGE_MODEL", "claude-sonnet-4-6"))
    args = ap.parse_args()
    if args.second_model:
        os.environ["ANTHROPIC_VERIFICATION_SECOND_MODEL"] = args.second_model
    if args.stage1:
        result = run_golden(None)
        print(json.dumps(result, indent=2))
        print("written", _write("stage1", result))
    if args.models:
        result = measure_models([m.strip() for m in args.models.split(",") if m.strip()], args.runs)
        print(json.dumps(result, indent=2))
        print("written", _write("verifier", {"runs": args.runs, "models": result}))
    if args.production_golden:
        runs = [run_golden(lambda: grounding_verifier.make_verifier(_guard(LLMRouter())))
                for _ in range(args.production_golden)]
        result = {"runs": len(runs),
                  "verifiers": [LLMRouter().model_for(grounding_verifier.TASK_TYPE),
                                LLMRouter().model_for(grounding_verifier.SECOND_TASK_TYPE)],
                  "nr05_violations_worst_run": max(len(r["false_supported"]) + len(r["unlabelled_facts"])
                                                   + len(r["flagged_opinions"]) for r in runs),
                  "mean_supported_recall": round(sum(r["supported_recall"] for r in runs) / len(runs), 3),
                  "missed_ids": sorted({i for r in runs for i in r["supported_missed"]}),
                  "violation_ids": sorted({i for r in runs for i in r["false_supported"] + r["unlabelled_facts"]})}
        print(json.dumps(result, indent=2))
        print("written", _write("production-golden", result))
    if args.live_memo:
        result = live_memo(args.live_memo, args.judge)
        print(json.dumps(result, indent=2))
        print("written", _write("live-memo", {"judge": args.judge, "production_verifier_task": str(
            grounding_verifier.TASK_TYPE), **result}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
