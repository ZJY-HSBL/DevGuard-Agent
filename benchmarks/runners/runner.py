"""Benchmark runner: executes methods over a split and persists raw artifacts."""

from __future__ import annotations

import csv
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from benchmarks.baselines.methods import ALL_METHODS, build_method
from benchmarks.datasets.loader import load_visible_tasks, validate_dataset
from benchmarks.evaluators.metrics import summarize
from benchmarks.evaluators.repair import IndependentEvaluator
from benchmarks.schema import EvalVerdict, MethodResult

RESULTS_ROOT = Path(__file__).resolve().parents[1] / "results"


def _git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, timeout=5,
        ).stdout.strip()
    except Exception:
        return "unknown"


def validate(split: str) -> dict[str, object]:
    problems = validate_dataset(split)
    tasks = load_visible_tasks(split)
    return {
        "split": split,
        "dataset_version": split + "-v1",
        "task_count": len(tasks),
        "problems": problems,
        "valid": not problems,
    }


def run_benchmark(
    split: str,
    source_root: Path,
    methods: list[str] | None = None,
    run_id: str | None = None,
) -> dict[str, object]:
    problems = validate_dataset(split)
    if problems:
        raise ValueError(f"dataset invalid: {problems}")
    tasks = load_visible_tasks(split)
    method_names = methods or [m().name for m in ALL_METHODS]
    run_id = run_id or f"run-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    out_dir = RESULTS_ROOT / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    config = {
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "git_commit": _git_commit(),
        "split": split,
        "dataset_version": split + "-v1",
        "methods": method_names,
        "mode": "stub_rule_based_NOT_real_llm",
        "source_root": str(source_root),
        "python": "3.11",
    }
    (out_dir / "config.json").write_text(
        json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    evaluator = IndependentEvaluator(source_root, split)
    all_results: list[MethodResult] = []
    all_verdicts: list[EvalVerdict] = []
    traces: list[dict[str, object]] = []

    for method_name in method_names:
        baseline = build_method(method_name)
        for task in tasks:
            t0 = time.monotonic()
            try:
                result = baseline.solve(task, source_root)
            except Exception as exc:  # noqa: BLE001 - keep other samples
                result = MethodResult(task.task_id, method_name,
                                      error=f"solver error: {exc}")
            result.duration_ms = int((time.monotonic() - t0) * 1000)
            verdict = evaluator.evaluate(result)
            all_results.append(result)
            all_verdicts.append(verdict)
            traces.append({
                "task_id": task.task_id, "method": method_name,
                "candidate_locations": result.candidate_locations,
                "patch": result.patch, "status": verdict.repair_status,
                "duration_ms": result.duration_ms,
            })

    # Per-task raw results (jsonl) — task-level, not aggregated.
    with (out_dir / "per_task_results.jsonl").open("w", encoding="utf-8") as f:
        for r, v in zip(all_results, all_verdicts):
            f.write(json.dumps({
                "task_id": r.task_id, "method": r.method,
                "candidate_locations": r.candidate_locations,
                "patch": r.patch, "tool_calls": r.tool_calls,
                "model_calls": r.model_calls, "duration_ms": r.duration_ms,
                "repair_status": v.repair_status,
                "top1": v.top1_correct, "top3": v.top3_correct,
                "top5": v.top5_correct, "mrr": v.reciprocal_rank,
            }, ensure_ascii=False) + "\n")

    # Metrics per method.
    summary: dict[str, object] = {}
    for method_name in method_names:
        rs = [r for r in all_results if r.method == method_name]
        vs = [v for v in all_verdicts if v.method == method_name]
        summary[method_name] = summarize(vs, rs)
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    with (out_dir / "metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["method", *[k for k in next(iter(summary.values())).keys()]])
        for name, metrics in summary.items():
            w.writerow([name, *[metrics.get(k, "") for k in metrics]])

    # Failures.
    with (out_dir / "failures.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["task_id", "method", "status", "reason"])
        for v in all_verdicts:
            if v.repair_status != "independently_verified":
                w.writerow([v.task_id, v.method, v.repair_status,
                            v.detail.get("reason") or v.detail.get("apply_error")
                            or v.detail.get("pytest_stdout_tail", "")[:200]])

    (out_dir / "execution_traces.jsonl").write_text(
        "\n".join(json.dumps(t, ensure_ascii=False) for t in traces) + "\n",
        encoding="utf-8",
    )
    return {"run_id": run_id, "output_dir": str(out_dir), "summary": summary}
