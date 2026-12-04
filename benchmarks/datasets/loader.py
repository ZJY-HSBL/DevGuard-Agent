"""Dataset loader: reads visible tasks + evaluator-only manifests from JSON.

Ground truth (gold patch, hidden tests, defect locations) lives in manifests/
and is loaded only by the evaluator, never by baselines or the Agent.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from benchmarks.schema import EvalManifest, VisibleTask

DATASETS_ROOT = Path(__file__).resolve().parent
DEV_DIR = DATASETS_ROOT / "dev"
TEST_DIR = DATASETS_ROOT / "test"
MANIFESTS_DIR = DATASETS_ROOT / "manifests"


def load_visible_tasks(split: str = "dev") -> list[VisibleTask]:
    if split not in {"dev", "test"}:
        raise ValueError("Unknown dataset split")
    base = DEV_DIR if split == "dev" else TEST_DIR
    tasks: list[VisibleTask] = []
    for path in sorted(base.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        tasks.append(VisibleTask(**data["visible"]))
    return tasks


def load_manifest(task_id: str) -> EvalManifest:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", task_id):
        raise ValueError("Invalid task identifier")
    path = MANIFESTS_DIR / f"{task_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"No eval manifest for task {task_id}")
    return EvalManifest(**json.loads(path.read_text(encoding="utf-8")))


def validate_dataset(split: str = "dev") -> list[str]:
    """Structural + quality checks (no LLM). Returns a list of problems."""
    problems: list[str] = []
    tasks = load_visible_tasks(split)
    if not tasks:
        problems.append(f"split '{split}' has no tasks")
        return problems
    seen: set[str] = set()
    for t in tasks:
        if t.task_id in seen:
            problems.append(f"duplicate task_id {t.task_id}")
        seen.add(t.task_id)
        try:
            m = load_manifest(t.task_id)
        except FileNotFoundError as exc:
            problems.append(str(exc))
            continue
        if not m.defect_locations:
            problems.append(f"{t.task_id}: no defect locations (Top-K impossible)")
        defect_files = {loc.split("::")[0] for loc in m.defect_locations}
        if any(f not in t.allowed_files for f in defect_files):
            problems.append(f"{t.task_id}: defect location outside allowed_files")
        if not m.hidden_tests:
            problems.append(f"{t.task_id}: no hidden tests (cannot independently verify)")
        if not m.gold_patch.strip():
            problems.append(f"{t.task_id}: empty gold patch (dataset invalid)")
    return problems
