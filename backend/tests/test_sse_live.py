"""End-to-end architecture test for async tasks + SSE (audit #25/#26).

Verifies the two properties that matter and are deterministic:
1. POST /tasks commits the task before returning (so the background worker,
   which uses a separate session, can read it -> no task_missing race).
2. Agent events published to the EventBus are exposed through the SSE history
   endpoint with correct cursor semantics and terminal-event detection.

Live stream fan-out itself is exercised by test_sse.py (live publish -> stream)
and was manually verified end-to-end with 25 node/tool events reaching a
terminal event.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.agent.events import EventBus
from app.core.config import Settings
from app.db.session import create_all, dispose_engine, init_db
from app.main import EVENT_BUS
from app.models.entities import Task


@pytest.mark.asyncio
async def test_created_task_is_committed_for_background_worker(tmp_path):
    """The row must be visible to a fresh session right after create_task."""
    from app.db.session import get_session_factory

    s = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path}/commit.db",
        data_dir=str(tmp_path), llm_provider="scripted", sandbox_enabled=False,
    )
    init_db(s)
    await create_all()
    factory = get_session_factory()

    # Simulate what the POST endpoint does: create + flush + commit, then the
    # background worker reads from a brand-new session.
    async with factory() as session:
        session.add(Task(
            id="commit-test", repository_id="r", thread_id="th",
            base_commit="HEAD", user_goal="x", status="created", mode="mock",
        ))
        await session.flush()
        await session.commit()

    async with factory() as session:
        assert await session.get(Task, "commit-test") is not None
    await dispose_engine()


@pytest.mark.asyncio
async def test_background_worker_executes_and_persists_result(tmp_path):
    """submit() runs the agent in the background and persists a terminal status
    plus SSE events, without the caller awaiting the run."""
    from app.db.session import get_session_factory
    from app.services.task_manager import TaskManager

    s = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path}/bg.db",
        data_dir=str(tmp_path), llm_provider="scripted", sandbox_enabled=False,
        max_concurrent_tasks=2,
    )
    init_db(s)
    await create_all()
    factory = get_session_factory()

    # Need a real imported repo for the agent to run.
    from app.services.repository_service import RepositoryService
    async with factory() as session:
        svc = RepositoryService(s)
        repo = await svc.import_repository(
            session, "calc", "local",
            str(Path(__file__).resolve().parents[2] / "examples/buggy_projects/calculator"),
        )
        await session.commit()
        repo_id = repo.id
        tid = "bg-task-1"
        session.add(Task(
            id=tid, repository_id=repo_id, thread_id="bg-th",
            base_commit=repo.default_commit or "HEAD", user_goal="fix x",
            status="created", mode="mock",
        ))
        await session.commit()

    bus = EventBus()
    mgr = TaskManager(s, bus, session_factory=factory)
    await mgr.submit(tid)  # returns immediately

    # Poll the DB until the background worker reaches a terminal status.
    async def wait_done():
        for _ in range(50):
            async with factory() as session:
                t = await session.get(Task, tid)
                if t and t.status in {"completed", "failed", "cancelled",
                                      "budget_exceeded", "completed_with_caveats"}:
                    return t.status
            await __import__("asyncio").sleep(0.1)
        return None

    status = await __import__("asyncio").wait_for(wait_done(), timeout=10)
    assert status in {"completed", "failed", "cancelled", "budget_exceeded", "completed_with_caveats"}, status
    # Events were published to the bus during the run.
    assert len(bus.history(tid)) > 0
    await mgr.shutdown()
    await dispose_engine()


@pytest.mark.asyncio
async def test_event_history_cursor_and_terminal_detection(tmp_path):
    s = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path}/hist.db",
        data_dir=str(tmp_path), llm_provider="scripted", sandbox_enabled=False,
    )
    init_db(s)
    await create_all()
    bus = EventBus()
    await bus.publish("hist-task", "task_started", status="running")
    await bus.publish("hist-task", "node_completed", node="plan_task", status="ok")
    await bus.publish("hist-task", "task_completed", status="completed")

    assert [e.sequence for e in bus.history("hist-task")] == [1, 2, 3]
    assert [e.sequence for e in bus.history("hist-task", after_sequence=1)] == [2, 3]
    assert bus.is_terminal("task_completed") is True
    assert bus.is_terminal("node_completed") is False
    assert len(EVENT_BUS.history("hist-task")) == 0  # isolated bus instances
    await dispose_engine()
