"""Patch engine unit tests: validation, apply, rollback, path safety."""

from pathlib import Path

import pytest

from app.core.config import Settings
from app.repair.patch_engine import (
    PatchEngine, PathPolicyLike, parse_unified_diff, validate_patch,
)
from app.core.security import SecurityError

DIFF = """--- a/calculator.py
+++ b/calculator.py
@@ -22,4 +22,7 @@
 def average(values):
     \"\"\"Return the arithmetic mean of values.\"\"\"
+    if not values:
+        return 0.0
     return sum(values) / len(values)
"""


def test_parse_diff():
    parsed = parse_unified_diff(DIFF)
    assert "calculator.py" in parsed
    ops = parsed["calculator.py"]
    assert any(op == "+" and "if not values" in text for op, text in ops)


def test_path_traversal_rejected():
    root = Path("/workspace")
    with pytest.raises(SecurityError):
        PathPolicyLike.resolve(root, "../../etc/passwd")
    with pytest.raises(SecurityError):
        PathPolicyLike.resolve(root, "/etc/passwd")


def test_validate_and_apply_and_rollback(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    original = "def average(values):\n    return sum(values) / len(values)\n"
    (src / "calculator.py").write_text(original)

    s = Settings(data_dir=tmp_path / "data", sandbox_enabled=False)
    s.ensure_dirs()
    engine = PatchEngine(s)

    # Use a simpler exact-match diff for this small file.
    diff = """--- a/calculator.py
+++ b/calculator.py
@@ -1,2 +1,4 @@
 def average(values):
+    if not values:
+        return 0.0
     return sum(values) / len(values)
"""
    validation = validate_patch(diff, src, s)
    assert validation.valid, validation.errors

    workspace = engine.create_workspace(src, "test-task")
    result = engine.apply(workspace, diff)
    assert result.applied, result.message
    patched = (workspace / "calculator.py").read_text()
    assert "if not values" in patched
    # Original untouched
    assert (src / "calculator.py").read_text() == original

    rolled = engine.rollback(workspace)
    assert rolled is True
    assert (workspace / "calculator.py").read_text() == original


def test_syntax_error_rejected(tmp_path):
    s = Settings(data_dir=tmp_path / "data", sandbox_enabled=False)
    f = tmp_path / "m.py"
    f.write_text("def f():\n    return 1\n")
    bad_diff = """--- a/m.py
+++ b/m.py
@@ -1,2 +1,3 @@
 def f():
+    this is not valid python !!!
     return 1
"""
    v = validate_patch(bad_diff, tmp_path, s)
    assert not v.valid
    assert any("syntax" in e.lower() for e in v.errors)
