"""Tests for true service-restart checkpoint recovery (audit gap #10).

Persistence is verified by creating a NEW AgentService (new saver + new compiled
graph) against the same SQLite file — not merely resuming inside one process.
"""

from __future__ import annotations


from pathlib import Path

import pytest

from app.agent.checkpointer import PersistentCheckpointer
from app.agent.service import AgentService
from app.core.config import Settings


@pytest.mark.asyncio
async def test_checkpointer_persists_across_instances(tmp_path):
    """A checkpoint written by one saver is readable by a brand-new saver."""
    from typing import TypedDict
    from langgraph.graph import StateGraph

    class S(TypedDict):
        x: int

    db = tmp_path / "cp.sqlite"

    def step(s):
        return {"x": s["x"] + 1}

    def build(saver):
        g = StateGraph(S)
        g.add_node("step", step)
        g.add_edge("__start__", "step")
        g.add_edge("step", "__end__")
        return g.compile(checkpointer=saver)

    cfg = {"configurable": {"thread_id": "t-restart"}}

    p1 = PersistentCheckpointer(db)
    saver1 = await p1.connect()
    await build(saver1).ainvoke({"x": 0}, cfg)
    await p1.close()  # simulate service shutdown

    p2 = PersistentCheckpointer(db)  # brand-new saver + graph
    saver2 = await p2.connect()
    state = await build(saver2).aget_state(cfg)
    assert state.values["x"] == 1
    await p2.close()


@pytest.mark.asyncio
async def test_agent_service_restart_resume(tmp_path):
    """Full AgentService: run once, shut down, restart with same thread_id,
    confirm final state is recovered without re-executing."""
    db = str(tmp_path / "agent_cp.sqlite")
    s = Settings(
        data_dir=str(tmp_path),
        checkpoint_persistent=True,
        checkpoint_db=db,
        database_url=f"sqlite+aiosqlite:///{tmp_path}/t.db",
        sandbox_image="devguard-test-runtime:0.1.0",
        max_agent_steps=14,
    )
    s.ensure_dirs()

    svc1 = AgentService(s)
    out1 = await svc1.run(
        "t-repair", str(Path(__file__).resolve().parents[2] / "examples/buggy_projects/calculator"),
        "abc123", "检查边界缺陷", thread_id="thread-restart-1",
    )
    assert out1["result"].get("step_count", 0) > 0
    await svc1.aclose()  # simulate shutdown

    # Brand-new service against the same checkpoint DB.
    svc2 = AgentService(s)
    snap = await svc2.asnapshot("thread-restart-1")
    assert snap is not None, "checkpoint must survive service restart"
    recovered = snap["values"]
    assert recovered.get("step_count", 0) == out1["result"].get("step_count", 0)
    assert recovered.get("task_status") in ("completed", "completed_with_caveats",
                                            "waiting_approval", "running", "failed")
    # Resume should read terminal state without re-running (duration ~0).
    out2 = await svc2.run("", "", "", "", thread_id="thread-restart-1", resume=True)
    assert out2["result"].get("step_count", 0) == recovered.get("step_count", 0)
    await svc2.aclose()
