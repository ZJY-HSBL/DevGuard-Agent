"""Agent state schema.

Design rule: state stores references, summaries and content hashes — NOT full
source code or full logs. Large artifacts live in files/DB and are referenced.
"""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langgraph.graph.message import add_messages


def merge_list(left: list | None, right: list | None) -> list:
    """Reducer that appends lists (used for event logs, patch history)."""
    return (left or []) + (right or [])


class AgentState(TypedDict, total=False):
    # --- Identity ---
    task_id: str
    thread_id: str
    repository_id: str
    repo_path: str
    base_commit: str
    user_goal: str

    # --- Conversation / planning ---
    messages: Annotated[list, add_messages]
    task_plan: list[dict[str, Any]]
    current_step: str

    # --- Context ---
    repository_summary: dict[str, Any]
    retrieved_context: list[dict[str, Any]]

    # --- Fault localization ---
    candidate_locations: list[dict[str, Any]]

    # --- Tooling ---
    tool_calls: Annotated[list[dict[str, Any]], merge_list]
    tool_results: Annotated[list[dict[str, Any]], merge_list]
    pending_action: dict[str, Any] | None

    # --- Testing ---
    baseline_tests: dict[str, Any]
    generated_tests: list[dict[str, Any]]
    failure_signatures: Annotated[list[str], merge_list]

    # --- Repair ---
    current_patch: dict[str, Any] | None
    patch_history: Annotated[list[dict[str, Any]], merge_list]
    verification_results: Annotated[list[dict[str, Any]], merge_list]

    # --- Budget & control ---
    retry_count: int
    step_count: int
    token_usage: int
    execution_budget: dict[str, Any]
    approval_status: str  # pending | approved | rejected
    # NOTE: 'checkpoint_id' is a reserved LangGraph channel name. We store the
    # checkpoint reference under this key; it carries the checkpoint_id semantics.
    graph_checkpoint_id: str | None
    error_info: str | None
    task_status: str  # running | waiting_approval | completed | failed | cancelled
    final_report: str | None
    mode: str  # mock | real
