"""Build the real LangGraph agent state graph.

This is NOT a fixed workflow: select_action uses the LLM provider to choose the
next action from a validated candidate tool set, and conditional edges route by
live state. Deterministic safety gates (budget, verification, approval) are edges
implemented as program rules.
"""

from __future__ import annotations

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from app.agent import router
from app.agent.nodes.core_nodes import (
    inspect_repository,
    make_initialize,
    make_select_action,
    plan_task,
    retrieve_context,
    understand_goal,
)
from app.agent.nodes.execution_nodes import (
    finalize_task,
    generate_test,
    human_review,
    localize_fault,
    make_execute_tool,
    make_generate_patch,
    make_recover,
    make_verify_patch,
    observe_result,
    replan_task,
)
from app.agent.state import AgentState
from app.core.config import Settings
from app.core.logging import get_logger
from app.providers.base import LLMProvider
from app.repair.patch_engine import PatchEngine
from app.repair.verifier import PatchVerifier
from app.tools.registry import ToolRegistry

logger = get_logger("graph")


def build_agent_graph(
    settings: Settings,
    provider: LLMProvider,
    registry: ToolRegistry,
    checkpointer=None,
    patch_engine: PatchEngine | None = None,
    patch_verifier: PatchVerifier | None = None,
):
    # Build repair engine components if not injected (real regression verification
    # is wired into verify_patch — audit gap #5/#6).
    if patch_engine is None:
        patch_engine = PatchEngine(settings)
    if patch_verifier is None:
        from app.testing.runner import TestRunner
        patch_verifier = PatchVerifier(settings, TestRunner(settings), patch_engine)

    builder = StateGraph(AgentState)

    builder.add_node("initialize_task", make_initialize(settings))
    builder.add_node("inspect_repository", inspect_repository)
    builder.add_node("understand_goal", understand_goal)
    builder.add_node("plan_task", plan_task)
    builder.add_node("select_action", make_select_action(provider, registry))
    builder.add_node("retrieve_context", retrieve_context)
    builder.add_node(
        "execute_tool",
        make_execute_tool(registry, lambda s: s.get("repo_path", "")),
    )
    builder.add_node("observe_result", observe_result)
    builder.add_node("localize_fault", localize_fault)
    builder.add_node("generate_test", generate_test)
    builder.add_node("generate_patch", make_generate_patch(provider))
    builder.add_node(
        "verify_patch",
        make_verify_patch(settings, patch_engine, patch_verifier),
    )
    builder.add_node("recover_from_failure", make_recover(provider))
    builder.add_node("replan_task", replan_task)
    builder.add_node("human_review", human_review)
    builder.add_node("finalize_task", finalize_task)

    builder.add_edge(START, "initialize_task")
    builder.add_conditional_edges("initialize_task", router.route_after_init)
    builder.add_conditional_edges("inspect_repository", router.route_after_inspect)
    builder.add_edge("understand_goal", "plan_task")
    builder.add_conditional_edges("plan_task", router.route_after_plan)
    builder.add_conditional_edges("select_action", router.route_after_action)
    builder.add_edge("retrieve_context", "observe_result")
    builder.add_edge("execute_tool", "observe_result")
    builder.add_conditional_edges("observe_result", router.route_after_observe)
    builder.add_conditional_edges("localize_fault", router.route_after_localize)
    builder.add_edge("generate_test", "select_action")
    builder.add_edge("generate_patch", "verify_patch")
    builder.add_conditional_edges("verify_patch", router.route_after_verify)
    builder.add_conditional_edges("recover_from_failure", router.route_after_recover)
    builder.add_conditional_edges("replan_task", router.route_after_replan)
    builder.add_conditional_edges("human_review", router.route_after_review)
    builder.add_edge("finalize_task", END)

    cp = checkpointer if checkpointer is not None else InMemorySaver()
    graph = builder.compile(checkpointer=cp, interrupt_before=["human_review"])
    logger.info("agent_graph_compiled", nodes=len(builder.nodes))
    return graph
