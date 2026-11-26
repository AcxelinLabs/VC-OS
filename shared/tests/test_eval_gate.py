"""F02-T11: the release eval gate (tools/eval/eval_gate.py) evaluates what production runs."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _gate():
    spec = importlib.util.spec_from_file_location("eval_gate", ROOT / "tools" / "eval" / "eval_gate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_gate_measures_the_task_type_each_call_site_really_uses():
    """A re-routing in code (e.g. NER moved to another tier) must change the gate too."""
    for task, (path, task_type) in _gate().ROUTED_TASKS.items():
        source = (ROOT / path).read_text(encoding="utf-8")
        assert f"TaskType.{task_type.name}" in source, (task, path, task_type)


def test_every_gate_check_has_a_threshold_with_a_source():
    thresholds = json.loads((ROOT / "evals" / "thresholds.json").read_text(encoding="utf-8"))
    names = {"injection_detection", "grounding_golden", "grounding_live",
             *(f"model_quality.{t}" for t in _gate().ROUTED_TASKS)}
    assert names <= set(thresholds["checks"])
    for name in names:
        limits = thresholds["checks"][name]
        assert limits.get("source"), name
        assert any(k.endswith(("_min", "_max")) for k in limits), name


def test_check_fails_on_a_missed_or_unmeasured_threshold():
    check = _gate()._check
    assert check("x", {"recall": 1.0, "errors": 0}, {"recall_min": 0.95, "errors_max": 0})["passed"]
    failed = check("x", {"recall": 0.9}, {"recall_min": 0.95, "errors_max": 0})
    assert not failed["passed"]
    assert failed["failures"] == ["recall=0.9 < 0.95", "errors: not measured"]


def test_injection_check_runs_the_real_detectors_on_the_corpus():
    result = _gate().check_injection({"attack_recall_min": 1.0, "benign_false_positive_rate_max": 0.0,
                                      "source": "test"})
    assert result["passed"], result
    assert result["measured"]["attacks"] > 10 and result["measured"]["benign"] > 10
