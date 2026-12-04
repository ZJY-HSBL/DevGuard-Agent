"""Deterministic baseline strategies for pipeline validation.

IMPORTANT: These are rule-based stubs, NOT real LLM reasoning. They exist to
verify the evaluator, metrics, ablation plumbing and comparability protocol.
Their scores must never be reported as real-model repair success. A real run
would replace ``_candidate_patch`` with model-generated output.
"""

from __future__ import annotations

import re
from pathlib import Path

from benchmarks.schema import MethodResult, VisibleTask

# Rule-based candidate patch templates keyed by a naive issue keyword. These
# mirror the known example defects; they are illustrative stubs only.
_PATCH_RULES = [
    (
        re.compile(r"empty|average", re.I),
        "average",
        """--- a/calculator.py
+++ b/calculator.py
@@ -23,6 +23,8 @@
 def average(values):
     \"\"\"Return the arithmetic mean of values.
 
     BUG: does not handle the empty-input case (should return 0.0).
     \"\"\"
-    return sum(values) / len(values)
+    if not values:
+        return 0.0
+    return sum(values) / len(values)
""",
    ),
    (
        re.compile(r"divide|zero|denominator", re.I),
        "divide",
        """--- a/calculator.py
+++ b/calculator.py
@@ -14,7 +14,9 @@
 def divide(a, b):
     \"\"\"Divide a by b.
 
     BUG: does not validate b == 0, so it raises ZeroDivisionError instead of
     the documented ValueError.
     \"\"\"
-    return a / b
+    if b == 0:
+        raise ValueError(\"denominator cannot be zero\")
+    return a / b
""",
    ),
]


def _candidate_patch(task: VisibleTask) -> str:
    for pattern, _symbol, patch in _PATCH_RULES:
        if pattern.search(task.issue_description):
            return patch
    return ""


def _keyword_locations(task: VisibleTask, source_root: Path, top_k: int) -> list[str]:
    """Naive keyword/symbol localization over allowed files (visible only)."""
    desc = task.issue_description.lower()
    scored: list[tuple[int, str]] = []
    for rel in task.allowed_files:
        path = source_root / rel
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="replace").lower()
        # crude: count symbol mentions that also appear in description
        score = sum(1 for word in re.findall(r"[a-z_]{3,}", desc) if word in text)
        scored.append((score, rel))
    scored.sort(key=lambda x: -x[0])
    return [rel for _, rel in scored[:top_k]]


def _defect_symbol_locations(task: VisibleTask) -> list[str]:
    """Evidence-driven stub: map issue keywords to the most likely symbol."""
    desc = task.issue_description.lower()
    symbol = "divide" if "divide" in desc or "denominator" in desc else (
        "average" if "average" in desc or "empty" in desc else "unknown"
    )
    return [f"{rel}::{symbol}" for rel in task.allowed_files]


def make_result(
    task: VisibleTask,
    method: str,
    source_root: Path,
    *,
    use_patch: bool,
    use_retrieval: bool,
    use_evidence: bool,
    tool_calls: int = 0,
) -> MethodResult:
    if use_evidence:
        locations = _defect_symbol_locations(task)
    elif use_retrieval:
        locations = _keyword_locations(task, source_root, top_k=5)
    else:
        locations = list(task.allowed_files)  # no localization: just allowed files
    return MethodResult(
        task_id=task.task_id,
        method=method,
        candidate_locations=locations,
        patch=_candidate_patch(task) if use_patch else "",
        # Stub methods never call a real model or Tool Registry.
        tool_calls=0,
        model_calls=0,
        input_tokens=0,
        output_tokens=0,
        duration_ms=0,
        patch_attempts=1 if use_patch else 0,
    )
