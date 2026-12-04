"""Dependency-free checks of the explicitly scripted demo and strict diff."""
import ast
import difflib
import shutil
from pathlib import Path

import pytest

from app.providers.demo_fixture import DEMO_GOAL, demo_patch
from app.repair.strict_diff import apply_hunks, parse_edits

ROOT = Path(__file__).resolve().parents[2] / "examples/buggy_projects/calculator_repair"
BASELINE = {"exit_code": 1, "has_tests": True, "failed_ids": ["test_calculator::test_average_empty"]}


def test_fixture_patch_only_changes_expected_function():
    candidate = demo_patch(DEMO_GOAL, ROOT, BASELINE)
    assert candidate and candidate["source"] == "scripted_fixture"
    changes = parse_edits(candidate["unified_diff"])
    assert set(changes) == {"calculator.py"}
    old = (ROOT / "calculator.py").read_text()
    new = apply_hunks(old, changes["calculator.py"])
    assert new == old.replace("    return sum(values) / len(values)\n",
                              "    if not values:\n        return 0.0\n    return sum(values) / len(values)\n")
    ast.parse(new)
    assert (ROOT / "calculator.py").read_text() == old


@pytest.mark.parametrize("baseline", [
    {}, {**BASELINE, "exit_code": 0}, {**BASELINE, "timed_out": True},
    {**BASELINE, "failed_ids": ["test_calculator::other"]},
    {**BASELINE, "failed_ids": ["test_calculator::test_average_empty", "other"]},
])
def test_fixture_refuses_missing_or_wrong_evidence(baseline):
    assert demo_patch(DEMO_GOAL, ROOT, baseline) is None


def test_fixture_requires_opt_in_and_exact_contents(tmp_path):
    assert demo_patch("fix anything", ROOT, BASELINE) is None
    shutil.copytree(ROOT, tmp_path / "changed")
    root = tmp_path / "changed"
    p = root / "calculator.py"
    p.write_text(p.read_text() + "# different version\n")
    assert demo_patch(DEMO_GOAL, root, BASELINE) is None


def test_fixture_refuses_modified_tests(tmp_path):
    shutil.copytree(ROOT, tmp_path / "changed")
    root = tmp_path / "changed"
    (root / "test_calculator.py").write_text("# changed\n")
    assert demo_patch(DEMO_GOAL, root, BASELINE) is None


def test_fixture_refuses_symlink(tmp_path):
    (tmp_path / "calculator.py").symlink_to(ROOT / "calculator.py")
    shutil.copyfile(ROOT / "test_calculator.py", tmp_path / "test_calculator.py")
    assert demo_patch(DEMO_GOAL, tmp_path, BASELINE) is None


def make_diff(old, new):
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                       fromfile="a/m.py", tofile="b/m.py", n=1))


def test_strict_diff_multiple_separated_hunks():
    old = "".join(f"x{i} = {i}\n" for i in range(15))
    new = old.replace("x2 = 2\n", "x2 = 20\n").replace("x12 = 12\n", "x12 = 120\n")
    edits = parse_edits(make_diff(old, new))["m.py"]
    assert len(edits) == 2
    assert apply_hunks(old, edits) == new


def test_strict_diff_stale_context_rejected():
    old, new = "x = 1\ny = 2\n", "x = 3\ny = 2\n"
    edits = parse_edits(make_diff(old, new))["m.py"]
    with pytest.raises(ValueError, match="context mismatch"):
        apply_hunks("x = 9\ny = 2\n", edits)


@pytest.mark.parametrize("diff", [
    "--- a/m.py\n+++ b/n.py\n@@ -1 +1 @@\n-x\n+y\n",
    "--- a/m.py\n+++ b/m.py\n@@ -1,2 +1 @@\n-x\n+y\n",
    "--- a/m.py\n+++ b/m.py\n@@ -1 +1 @@\n x\n",
    "--- a/m.py\n+++ b/m.py\n",
    "",
])
def test_strict_diff_rejects_malformed(diff):
    with pytest.raises(ValueError):
        parse_edits(diff)


def test_strict_diff_rejects_wrong_target_offset():
    edits = parse_edits("--- a/m.py\n+++ b/m.py\n@@ -2 +1 @@\n-y\n+z\n")["m.py"]
    with pytest.raises(ValueError, match="offset mismatch"):
        apply_hunks("x\ny\n", edits)
