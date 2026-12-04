"""Metric aggregation over per-task verdicts (instruction 36)."""

from __future__ import annotations

from typing import Iterable

from benchmarks.schema import EvalVerdict, MethodResult


def _safe_mean(values: Iterable[float]) -> float:
    vals = list(values)
    return sum(vals) / len(vals) if vals else 0.0


def summarize(
    verdicts: list[EvalVerdict], results: list[MethodResult]
) -> dict[str, object]:
    """Compute a metric dict for one method over its evaluated tasks."""
    by_task_v = {v.task_id: v for v in verdicts}
    by_task_r = {r.task_id: r for r in results}
    ids = sorted(by_task_v)
    n = len(ids)
    if n == 0:
        return {"tasks": 0}

    solved = sum(
        1 for v in verdicts if v.repair_status == "independently_verified"
    )
    top1 = sum(1 for v in verdicts if v.top1_correct)
    top3 = sum(1 for v in verdicts if v.top3_correct)
    top5 = sum(1 for v in verdicts if v.top5_correct)
    mrr = _safe_mean(v.reciprocal_rank for v in verdicts)
    regressions = sum(1 for v in verdicts if v.regression_failed)

    rs = [by_task_r[i] for i in ids if i in by_task_r]
    return {
        "tasks": n,
        "repair_success_rate": round(solved / n, 4),
        "top1_accuracy": round(top1 / n, 4),
        "top3_accuracy": round(top3 / n, 4),
        "top5_accuracy": round(top5 / n, 4),
        "mrr": round(mrr, 4),
        "regression_failure_rate": round(regressions / n, 4),
        "avg_tool_calls": round(_safe_mean(r.tool_calls for r in rs), 2),
        "avg_model_calls": round(_safe_mean(r.model_calls for r in rs), 2),
        "avg_input_tokens": round(_safe_mean(r.input_tokens for r in rs), 2),
        "avg_output_tokens": round(_safe_mean(r.output_tokens for r in rs), 2),
        "avg_duration_ms": round(_safe_mean(r.duration_ms for r in rs), 2),
        "avg_patch_attempts": round(_safe_mean(r.patch_attempts for r in rs), 2),
        "status_counts": {
            s: sum(1 for v in verdicts if v.repair_status == s)
            for s in sorted({v.repair_status for v in verdicts})
        },
    }
