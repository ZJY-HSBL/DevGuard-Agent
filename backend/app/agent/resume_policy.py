"""Fail-closed checkpoint resume policy for the offline framework."""
from __future__ import annotations

from typing import Any

# These nodes only derive state or choose actions. Do not replay a node that
# may have started a sandbox process or applied a temporary patch before crash.
SAFE_PENDING = frozenset({
    "initialize_task", "inspect_repository", "understand_goal", "plan_task",
    "select_action", "retrieve_context", "observe_result", "localize_fault",
    "generate_test", "generate_patch", "recover_from_failure", "replan_task",
    "finalize_task",
})


def checkpoint_action(snapshot: dict[str, Any] | None, *, task_id: str,
                      base_commit: str, repo_path: str, goal: str, mode: str) -> str:
    """Return resume, restore_review, or restore_final; reject unsafe replay."""
    if not snapshot:
        raise ValueError("No persistent checkpoint is available; create a fresh task")
    values = snapshot.get("values") or {}
    expected = {"task_id": task_id, "base_commit": base_commit, "repo_path": repo_path,
                "user_goal": goal, "mode": mode}
    if any(values.get(k) != v for k, v in expected.items()):
        raise ValueError("Checkpoint identity, repository version or provider mode differs")
    pending = snapshot.get("next") or []
    if pending == ["human_review"]:
        return "restore_review"
    if not pending and values.get("final_report") and values.get("task_status") in {
        "completed", "completed_with_caveats", "failed", "budget_exceeded",
    }:
        return "restore_final"
    if len(pending) == 1 and pending[0] in SAFE_PENDING:
        return "resume"
    raise ValueError("Checkpoint may repeat a side effect; create a fresh task instead")
