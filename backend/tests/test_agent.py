"""Agent engine unit tests: routing, state, provider, graph."""

from __future__ import annotations

import pytest

from app.agent import router
from app.agent.graph.builder import build_agent_graph
from app.agent.state import AgentState
from app.core.config import Settings
from app.providers.scripted import ScriptedProvider
from app.tools.builtin import build_registry


def test_budget_exceeded_by_steps():
    state: AgentState = {
        "step_count": 45,
        "execution_budget": {"max_steps": 40},
    }
    assert router.budget_exceeded(state) is True


def test_budget_not_exceeded():
    state: AgentState = {"step_count": 5, "execution_budget": {"max_steps": 40}}
    assert router.budget_exceeded(state) is False


def test_route_verify_failed_goes_recover():
    state: AgentState = {
        "verification_results": [{"passed": False}],
        "step_count": 1,
        "execution_budget": {"max_steps": 40},
    }
    assert router.route_after_verify(state) == "recover_from_failure"


def test_route_verify_passed_requires_approval():
    state: AgentState = {
        "current_patch": {"unified_diff": "diff", "patch_hash": "test"},
        "verification_results": [{"passed": True, "engine_invoked": True, "patch_hash": "test"}],
        "step_count": 1,
        "execution_budget": {"max_steps": 40},
    }
    assert router.route_after_verify(state) == "human_review"


def test_route_review_pending_ends():
    state: AgentState = {"approval_status": "pending"}
    assert router.route_after_review(state) == "__end__"


def test_route_review_approved_finalizes():
    assert router.route_after_review({"approval_status": "approved"}) == "finalize_task"
    assert router.route_after_review({"approval_status": "rejected"}) == "finalize_task"


@pytest.mark.asyncio
async def test_scripted_provider_is_marked_estimated():
    p = ScriptedProvider()
    resp = await p.generate("sys", "goal")
    assert resp.token_estimated is True
    assert resp.provider == "scripted"
    assert resp.parsed is not None


@pytest.mark.asyncio
async def test_scripted_provider_state_aware():
    p = ScriptedProvider()
    r1 = await p.generate("sys", "evidence: {'has_baseline': False, 'candidates': 0}")
    assert r1.parsed["tool_name"] == "run_baseline_tests"
    r2 = await p.generate("sys", "evidence: {'has_baseline': True, 'has_search': False, 'candidates': 0}")
    assert r2.parsed["tool_name"] == "retrieve_code_chunks"
    r3 = await p.generate("sys", "evidence: {'has_baseline': True, 'has_search': True, 'candidates': 2, 'has_patch': False}")
    assert r3.parsed["action"] == "generate_patch"


def test_tool_registry_candidates_filtered():
    s = Settings(database_url="sqlite+aiosqlite:////tmp/test.db", sandbox_enabled=False)
    registry = build_registry(s, None)
    read_only = registry.candidates_for("read")
    assert "read_source_file" in read_only
    assert "run_baseline_tests" not in read_only  # execute-level tool filtered out
    all_tools = registry.candidates_for("execute")
    assert "run_baseline_tests" in all_tools


@pytest.mark.asyncio
async def test_tool_registry_validates_args(tmp_path):
    s = Settings(database_url="sqlite+aiosqlite:////tmp/test.db", sandbox_enabled=False)
    registry = build_registry(s, None)
    # Path traversal is rejected by the tool's security check at execution time.
    res = await registry.execute("read_source_file", {
        "repo_path": str(tmp_path), "relative_path": "../../etc/passwd"
    })
    assert res.success is False
    assert "rejected" in res.error.lower() or "escape" in res.error.lower()


def test_graph_builds(test_settings):
    s = test_settings
    p = ScriptedProvider()
    registry = build_registry(s, None)
    g = build_agent_graph(s, p, registry)
    assert "select_action" in g.nodes
    assert "verify_patch" in g.nodes
    assert "human_review" in g.nodes
