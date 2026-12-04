"""Conditional routing — deterministic state machine transitions.

Safety assertions (budget, approval, patch verification) are program rules and
CANNOT be overridden by LLM output.
"""

from __future__ import annotations

from typing import Literal

from app.agent.state import AgentState

NodeName = Literal[
    "inspect_repository", "understand_goal", "plan_task", "select_action",
    "retrieve_context", "execute_tool", "observe_result", "localize_fault",
    "generate_test", "generate_patch", "verify_patch", "recover_from_failure",
    "replan_task", "human_review", "finalize_task", "__end__",
]


def budget_exceeded(state: AgentState) -> bool:
    budget = state.get("execution_budget", {})
    if state.get("step_count", 0) >= budget.get("max_steps", 40):
        return True
    if state.get("retry_count", 0) >= budget.get("max_patch_attempts", 5):
        return True
    if state.get("token_usage", 0) > budget.get("token_budget", 10**9):
        return True
    return False


def has_verified_candidate(state: AgentState) -> bool:
    patch = state.get("current_patch") or {}
    results = state.get("verification_results") or []
    return bool(patch.get("unified_diff") and patch.get("patch_hash") and results
                and results[-1].get("engine_invoked") and results[-1].get("passed")
                and results[-1].get("patch_hash") == patch["patch_hash"])


def route_after_init(state: AgentState) -> NodeName:
    if state.get("task_status") in ("cancelled", "failed"):
        return "__end__"
    return "inspect_repository"


def route_after_inspect(state: AgentState) -> NodeName:
    if not state.get("repository_summary"):
        return "recover_from_failure"
    return "understand_goal"


def route_after_plan(state: AgentState) -> NodeName:
    if budget_exceeded(state):
        return "finalize_task"
    return "select_action"


def route_after_action(state: AgentState) -> NodeName:
    """Route based on the selected action of the current step."""
    if budget_exceeded(state):
        return "finalize_task"
    action = (state.get("pending_action") or {}).get("action", "")
    mapping: dict[str, NodeName] = {
        "retrieve_context": "retrieve_context",
        "localize_fault": "localize_fault",
        "generate_test": "generate_test",
        "generate_patch": "generate_patch",
        "verify_patch": "verify_patch",
        "recover_from_failure": "recover_from_failure",
        "replan_task": "replan_task",
        "human_review": "human_review",
        "finalize_task": "finalize_task",
    }
    if action == "human_review" and not has_verified_candidate(state):
        return "recover_from_failure"
    if action in mapping:
        return mapping[action]
    # Any tool-bearing action executes then observes.
    if (state.get("pending_action") or {}).get("tool_name"):
        return "execute_tool"
    return "retrieve_context"


def route_after_observe(state: AgentState) -> NodeName:
    if budget_exceeded(state):
        return "finalize_task"
    results = state.get("tool_results") or []
    if not results:
        return "recover_from_failure"
    latest = results[-1]
    if not latest.get("success"):
        return "recover_from_failure"
    data = latest.get("data", {})
    # Baseline/test evidence collected -> localize.
    if latest.get("tool_name") in ("run_baseline_tests", "run_targeted_tests") or data.get("failed_ids"):
        if not any(c.get("type") == "code_hit" for c in state.get("retrieved_context") or []):
            return "select_action"
        return "localize_fault"
    if (state.get("pending_action") or {}).get("action") == "generate_patch":
        return "generate_patch"
    return "select_action"


def route_after_localize(state: AgentState) -> NodeName:
    if not state.get("candidate_locations"):
        return "recover_from_failure"
    if (state.get("pending_action") or {}).get("action") == "generate_test":
        return "generate_test"
    return "generate_patch"


def route_after_verify(state: AgentState) -> NodeName:
    """Verification is the gate — no LLM override allowed."""
    if budget_exceeded(state):
        return "finalize_task"
    results = state.get("verification_results") or []
    if not results:
        return "recover_from_failure"
    if has_verified_candidate(state):
        # Verified patches still require human approval before export.
        return "human_review"
    return "recover_from_failure"


def route_after_recover(state: AgentState) -> NodeName:
    if budget_exceeded(state):
        return "finalize_task"
    action = (state.get("pending_action") or {}).get("action", "")
    if action in ("rollback", "switch_strategy", "replan_task"):
        return "replan_task"
    if action == "terminate":
        return "finalize_task"
    if action == "request_confirmation":
        return "human_review" if has_verified_candidate(state) else "finalize_task"
    return "select_action"


def route_after_replan(state: AgentState) -> NodeName:
    if budget_exceeded(state):
        return "finalize_task"
    return "select_action"


def route_after_review(state: AgentState) -> NodeName:
    status = state.get("approval_status", "pending")
    if status == "rejected":
        return "finalize_task"
    if status == "approved":
        return "finalize_task"
    # pending -> wait (interrupt); graph will resume externally
    return "__end__"
