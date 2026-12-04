"""Tests for the bounded background task manager and async task execution.

Covers audit gap #25: POST /tasks returns immediately, Agent runs in the
background, explicit state machine, cancellation, and restart reconciliation.
"""

from __future__ import annotations

import asyncio

import pytest

from app.core.config import Settings
from app.db.session import create_all, dispose_engine, get_session_factory, init_db
from app.models.entities import Task
from app.services.task_manager import TaskManager, can_transition


def test_state_machine_transitions():
    assert can_transition("created", "queued")
    assert can_transition("queued", "running")
    assert can_transition("running", "completed")
    assert can_transition("running", "cancelled")
    assert can_transition("cancelling", "cancelled")
    # Illegal / terminal edges.
    assert not can_transition("completed", "running")
    assert not can_transition("cancelled", "running")
    assert not can_transition("created", "completed")
    assert not can_transition("interrupted", "queued")


@pytest.mark.asyncio
async def test_reconcile_on_startup_marks_orphans(tmp_path):
    s = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path}/tm.db",
        data_dir=str(tmp_path), llm_provider="scripted", sandbox_enabled=False,
    )
    init_db(s)
    await create_all()
    factory = get_session_factory()
    async with factory() as session:
        for i, status in enumerate(["running", "queued", "completed"]):
            session.add(Task(
                id=f"orphan-{i}", repository_id="missing", thread_id=f"th-{i}",
                base_commit="HEAD", user_goal="x", status=status, mode="mock",
            ))
        await session.commit()

    from app.agent.events import EventBus
    mgr = TaskManager(s, EventBus(), session_factory=factory)
    count = await mgr.reconcile_on_startup()
    assert count == 2  # running + queued, not the completed one

    async with factory() as session:
        assert (await session.get(Task, "orphan-0")).status == "interrupted"
        assert (await session.get(Task, "orphan-1")).status == "interrupted"
        assert (await session.get(Task, "orphan-2")).status == "completed"
    await dispose_engine()


@pytest.mark.asyncio
async def test_submit_schedules_without_awaiting_run(tmp_path):
    """submit() schedules a coroutine but returns immediately (async execution)."""
    s = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path}/async.db",
        data_dir=str(tmp_path), llm_provider="scripted", sandbox_enabled=False,
    )
    init_db(s)
    await create_all()
    factory = get_session_factory()
    async with factory() as session:
        session.add(Task(
            id="tm-live", repository_id="no-repo", thread_id="tm-live-th",
            base_commit="HEAD", user_goal="x", status="created", mode="mock",
        ))
        await session.commit()

    from app.agent.events import EventBus
    mgr = TaskManager(s, EventBus(), session_factory=factory)
    await mgr.submit("tm-live")
    # submit() returns without waiting for _run to finish.
    assert mgr.status("tm-live")["in_memory"] is True
    await asyncio.sleep(0.2)  # let the background task settle
    await mgr.shutdown()
    await dispose_engine()


@pytest.mark.asyncio
async def test_cancel_terminal_task_is_noop(tmp_path):
    """A completed task cannot be cancelled (state machine guard)."""
    s = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path}/cancel.db",
        data_dir=str(tmp_path), llm_provider="scripted", sandbox_enabled=False,
    )
    init_db(s)
    await create_all()
    factory = get_session_factory()
    async with factory() as session:
        session.add(Task(
            id="tm-done", repository_id="missing", thread_id="tm-done-th",
            base_commit="HEAD", user_goal="x", status="completed", mode="mock",
        ))
        await session.commit()

    from app.agent.events import EventBus
    mgr = TaskManager(s, EventBus(), session_factory=factory)
    assert await mgr.cancel("tm-done") is False
    assert await mgr.cancel("does-not-exist") is False
    await dispose_engine()
