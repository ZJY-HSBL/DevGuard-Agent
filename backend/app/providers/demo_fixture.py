"""Explicit scripted patch for the bundled, version-locked demo only.

This is a test fixture, not an LLM-generated patch or an algorithm result.
"""
from __future__ import annotations

import difflib
import hashlib
from pathlib import Path
from typing import Any

DEMO_GOAL = "演示：修复 average 空输入缺陷"
_EXPECTED = {
    "calculator.py": "48b53977dcd59e22bd3e346ebafcdaaad2663755ec9cbeb8a63a490b754ac1bc",
    "test_calculator.py": "9d3c34cdd724a7fea6d6596e80fa305151849a23e1ba6f49c0d6db7d45104abe",
}


def demo_patch(goal: str, root: Path, baseline: dict[str, Any]) -> dict[str, Any] | None:
    """Require explicit opt-in, exact fixture contents and observed test failure."""
    if goal.strip() != DEMO_GOAL or baseline.get("exit_code") != 1:
        return None
    if not baseline.get("has_tests") or baseline.get("timed_out"):
        return None
    failed = baseline.get("failed_ids") or []
    if len(failed) != 1 or failed[0].split("::")[-1] != "test_average_empty":
        return None
    try:
        for name, digest in _EXPECTED.items():
            p = root / name
            if p.is_symlink() or not p.is_file() or p.stat().st_size > 10000:
                return None
            if hashlib.sha256(p.read_bytes()).hexdigest() != digest:
                return None
        old = (root / "calculator.py").read_text(encoding="utf-8")
    except OSError:
        return None
    new = old.replace("    return sum(values) / len(values)\n",
                      "    if not values:\n        return 0.0\n    return sum(values) / len(values)\n")
    diff = "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                        fromfile="a/calculator.py", tofile="b/calculator.py"))
    return {"unified_diff": diff, "target_files": ["calculator.py"],
            "rationale": "Scripted fixture / 预定义演示补丁（非模型生成）；仅适用于内置示例的固定版本。",
            "source": "scripted_fixture"}
