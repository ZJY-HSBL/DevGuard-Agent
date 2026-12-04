"""Core agent nodes: init, inspect, understand, plan, select, retrieve."""

from __future__ import annotations

import uuid
from typing import Any

from app.agent.prompts import SYSTEM_PROMPT, TOOL_ROUTER_PROMPT
from app.agent.state import AgentState
from app.analysis.ast_parser import analyze_project
from app.core.config import Settings
from app.core.logging import get_logger
from app.providers.base import LLMProvider
from app.tools.registry import ToolRegistry

logger = get_logger("nodes.core")

DEFAULT_DECISION = {
    "action": "execute_tool",
    "tool_name": "run_baseline_tests",
    "arguments": {},
    "evidence_refs": [],
    "expected_result": "collect baseline test evidence",
    "short_decision_summary": "collect baseline tests first",
}


def make_initialize(settings: Settings):
    def initialize_task(state: AgentState) -> dict[str, Any]:
        return {
            "thread_id": state.get("thread_id") or str(uuid.uuid4()),
            "step_count": 0,
            "retry_count": 0,
            "token_usage": 0,
            "task_status": "running",
            "approval_status": "pending",
            "mode": "mock" if settings.is_mock_mode else "real",
            "execution_budget": {
                "max_steps": settings.max_agent_steps,
                "max_tool_calls": settings.max_tool_calls,
                "max_patch_attempts": settings.max_patch_attempts,
                "max_same_failure_repeats": settings.max_same_failure_repeats,
                "token_budget": settings.token_budget or 10**9,
            },
            "tool_calls": [],
            "tool_results": [],
            "patch_history": [],
            "verification_results": [],
            "failure_signatures": [],
            "retrieved_context": [],
            "generated_tests": [],
        }

    return initialize_task


def inspect_repository(state: AgentState) -> dict[str, Any]:
    structure = analyze_project(state["repo_path"])
    summary = structure.summary()
    summary["test_files"] = structure.test_files
    summary["config_files"] = structure.config_files
    logger.info("repository_inspected", python_files=summary["python_files"], symbols=summary["total_symbols"])
    return {
        "repository_summary": summary,
        "step_count": state.get("step_count", 0) + 1,
        "current_step": "inspect_repository",
    }


def understand_goal(state: AgentState) -> dict[str, Any]:
    goal = state.get("user_goal", "")
    hints: list[str] = []
    lowered = goal.lower()
    if any(w in lowered for w in ("测试", "test", "覆盖")):
        hints.append("testing")
    if any(w in lowered for w in ("修复", "fix", "缺陷", "bug")):
        hints.append("repair")
    if any(w in lowered for w in ("边界", "boundary", "空", "empty")):
        hints.append("boundary")
    return {
        "retrieved_context": state.get("retrieved_context", []) + [
            {"type": "goal_hints", "hints": hints, "goal": goal}
        ],
        "step_count": state.get("step_count", 0) + 1,
        "current_step": "understand_goal",
    }


def plan_task(state: AgentState) -> dict[str, Any]:
    """Deterministic baseline plan; select_action adapts per step."""
    plan = [
        {"step": 1, "action": "execute_tool", "tool": "list_repository_tree", "done": False},
        {"step": 2, "action": "execute_tool", "tool": "run_baseline_tests", "done": False},
        {"step": 3, "action": "execute_tool", "tool": "inspect_file_symbols", "done": False},
        {"step": 4, "action": "localize_fault", "done": False},
        {"step": 5, "action": "generate_patch", "done": False},
        {"step": 6, "action": "verify_patch", "done": False},
        {"step": 7, "action": "human_review", "done": False},
        {"step": 8, "action": "finalize_task", "done": False},
    ]
    return {
        "task_plan": plan,
        "step_count": state.get("step_count", 0) + 1,
        "current_step": "plan_task",
    }


def make_select_action(provider: LLMProvider, registry: ToolRegistry):
    async def select_action(state: AgentState) -> dict[str, Any]:
        candidates = registry.candidates_for("execute")
        context = state.get("retrieved_context") or []
        has_search = any(c.get("type") == "code_hit" for c in context)
        evidence = {
            "steps": state.get("step_count", 0),
            "has_baseline": bool(state.get("baseline_tests")),
            "baseline_attempted": any(r.get("tool_name") == "run_baseline_tests"
                                      for r in state.get("tool_results") or []),
            "has_search": has_search,
            "candidates": len(state.get("candidate_locations") or []),
            "has_patch": bool(state.get("current_patch")),
            "last_results": (state.get("tool_results") or [])[-2:],
        }
        prompt = TOOL_ROUTER_PROMPT.format(
            goal=state.get("user_goal", ""),
            current_step=state.get("current_step", ""),
            step_count=state.get("step_count", 0),
            max_steps=state.get("execution_budget", {}).get("max_steps", 40),
            tool_budget=state.get("execution_budget", {}).get("max_tool_calls", 60) - len(state.get("tool_calls") or []),
            tools=", ".join(candidates),
            evidence=str(evidence)[:2000],
        )
        response = await provider.generate(SYSTEM_PROMPT, prompt)
        decision = response.parsed or DEFAULT_DECISION
        if not isinstance(decision, dict) or "action" not in decision:
            decision = DEFAULT_DECISION
        # Restrict tool_name to the validated candidate set.
        if decision.get("tool_name") and decision["tool_name"] not in candidates:
            decision["tool_name"] = ""
        logger.info(
            "action_selected",
            action=decision.get("action"),
            tool=decision.get("tool_name", ""),
            summary=str(decision.get("short_decision_summary", ""))[:120],
        )
        return {
            "pending_action": decision,
            "token_usage": state.get("token_usage", 0) + response.total_tokens,
            "step_count": state.get("step_count", 0) + 1,
            "current_step": "select_action",
        }

    return select_action


def retrieve_context(state: AgentState) -> dict[str, Any]:
    """Collect context from already-gathered evidence (no fabrication)."""
    results = state.get("tool_results") or []
    context: list[dict[str, Any]] = []
    for r in results[-5:]:
        data = r.get("data", {})
        if r.get("tool_name") == "search_code":
            for hit in data.get("hits", [])[:5]:
                context.append({
                    "type": "code_hit",
                    "path": hit.get("path"),
                    "line": hit.get("line"),
                    "text": hit.get("text"),
                })
    return {
        "retrieved_context": (state.get("retrieved_context") or []) + context,
        "step_count": state.get("step_count", 0) + 1,
        "current_step": "retrieve_context",
    }
