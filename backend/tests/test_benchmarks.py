"""Tests for the independent benchmark framework (instruction 30-41).

Verifies dataset validation, independent evaluation with hidden tests, metrics,
and that the evaluator never leaks ground truth to baselines. All stub mode.
"""

from __future__ import annotations

import sys
import os
import shutil

import pytest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmarks.baselines.methods import ALL_METHODS  # noqa: E402
from benchmarks.datasets.loader import (  # noqa: E402
    load_manifest, load_visible_tasks, validate_dataset,
)
from benchmarks.evaluators.metrics import summarize  # noqa: E402
from benchmarks.evaluators.repair import IndependentEvaluator  # noqa: E402
from benchmarks.schema import EvalVerdict, MethodResult  # noqa: E402

SRC = REPO_ROOT / "examples" / "buggy_projects" / "calculator"


def test_dataset_valid_and_manifest_separated():
    assert validate_dataset("dev") == []
    tasks = load_visible_tasks("dev")
    assert len(tasks) >= 2
    for t in tasks:
        m = load_manifest(t.task_id)
        assert m.hidden_tests and m.gold_patch.strip()
        # Visible task must NOT carry ground-truth fields.
        assert not hasattr(t, "gold_patch")
        assert not hasattr(t, "hidden_tests")


@pytest.mark.skipif(os.getenv("DEVGUARD_RUN_DOCKER_DEMO") != "1", reason="requires Docker")
def test_evaluator_accepts_gold_patch():
    ev = IndependentEvaluator(SRC)
    for task in load_visible_tasks("dev"):
        m = load_manifest(task.task_id)
        r = MethodResult(task.task_id, "gold", patch=m.gold_patch,
                         candidate_locations=m.defect_locations)
        v = ev.evaluate(r)
        assert v.repair_status == "independently_verified"
        assert v.hidden_tests_passed == v.hidden_tests_total


def test_evaluator_rejects_empty_patch():
    ev = IndependentEvaluator(SRC)
    task = load_visible_tasks("dev")[0]
    v = ev.evaluate(MethodResult(task.task_id, "empty", patch="",
                                 candidate_locations=[]))
    assert v.repair_status == "insufficient_evidence"


def test_evaluator_rejects_broken_patch():
    ev = IndependentEvaluator(SRC)
    task = load_visible_tasks("dev")[0]
    bad_patch = (
        "--- a/calculator.py\n+++ b/calculator.py\n"
        "@@ -1,1 +1,1 @@\n-def add(a, b):\n+def broken(:\n"
    )
    v = ev.evaluate(MethodResult(task.task_id, "broken", patch=bad_patch,
                                 candidate_locations=[]))
    assert v.repair_status == "verification_failed"
    assert "context" in str(v.detail.get("apply_error", ""))


def test_localization_granularity_distinguishes_methods():
    ev = IndependentEvaluator(SRC)
    m = load_manifest("calc-average-empty")
    file_only = ev._rrank(["calculator.py"], m.defect_locations)
    symbol = ev._rrank(["calculator.py::average"], m.defect_locations)
    assert file_only[1] is False  # file-only not a precise Top-1
    assert symbol[1] is True


def test_all_baselines_share_visible_only_inputs():
    tasks = load_visible_tasks("dev")
    for cls in ALL_METHODS:
        method = cls()
        for task in tasks:
            r = method.solve(task, SRC)
            assert r.task_id == task.task_id
            assert r.method == method.name
            # No baseline may read manifest fields.
            assert "gold" not in r.patch.lower()


def test_metrics_computation():
    verdicts = [
        EvalVerdict("t1", "m", "independently_verified", top1_correct=True,
                    reciprocal_rank=1.0),
        EvalVerdict("t2", "m", "verification_failed", top1_correct=False,
                    reciprocal_rank=0.0, regression_failed=True),
    ]
    results = [MethodResult("t1", "m", tool_calls=3),
               MethodResult("t2", "m", tool_calls=5)]
    s = summarize(verdicts, results)
    assert s["repair_success_rate"] == 0.5
    assert s["top1_accuracy"] == 0.5
    assert s["mrr"] == 0.5
    assert s["avg_tool_calls"] == 4.0
    assert s["regression_failure_rate"] == 0.5


def test_gold_patches_apply_strictly_without_execution(tmp_path):
    for task in load_visible_tasks("dev"):
        work = tmp_path / task.task_id
        shutil.copytree(SRC, work)
        manifest = load_manifest(task.task_id)
        ok, error = IndependentEvaluator._apply_patch(work, manifest.gold_patch, task.allowed_files)
        assert ok, error


def test_evaluator_rejects_test_target(tmp_path):
    path = tmp_path / "test_protected.py"
    path.write_text("x = 1\n")
    diff = "--- a/test_protected.py\n+++ b/test_protected.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n"
    ok, _ = IndependentEvaluator._apply_patch(tmp_path, diff, [path.name])
    assert not ok
    assert path.read_text() == "x = 1\n"
