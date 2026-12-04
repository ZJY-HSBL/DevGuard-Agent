"""Bounded in-process background task manager for Agent runs.

Design (audit gap #25 / user instruction 25):
- ``POST /tasks`` returns immediately with a task id; the Agent runs in a
  background asyncio task, so SSE subscribers see *live* node/tool events.
- A semaphore bounds concurrency on this single node (no Redis/Celery needed).
- An explicit state machine governs legal transitions; cancelled tasks can
  never persist a patch or a final result.
- Each run uses its own DB session (the request session is closed after POST
  returns). Final status/report is committed there.
- On startup, tasks left in non-terminal states from a prior process are
  reconciled to ``interrupted`` (they cannot be resumed in-process), while the
  persistent LangGraph checkpointer keeps their graph state for explicit resume.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agent.events import EventBus
from app.agent.resume_policy import checkpoint_action
from app.core.config import Settings
from app.core.logging import get_logger
from app.db.session import get_session_factory
from app.models.entities import Task
from app.services.task_service import TaskService

logger = get_logger("task_manager")

# Legal state transitions. Terminal states have no outgoing edges.
_TRANSITIONS: dict[str, set[str]] = {
    "created": {"queued", "cancelled"},
    "queued": {"running", "cancelled"},
    "running": {"completed", "failed", "cancelled", "cancelling",
                "budget_exceeded", "waiting_approval", "completed_with_caveats"},
    "waiting_approval": {"running", "cancelled", "completed"},
    "cancelling": {"cancelled"},
    # terminal:
    "completed": set(),
    "completed_with_caveats": set(),
    "failed": set(),
    "cancelled": set(),
    "budget_exceeded": set(),
    "interrupted": {"queued"},
}

_TERMINAL = {"completed", "completed_with_caveats", "failed", "cancelled", "budget_exceeded", "interrupted"}


class InvalidTransition(Exception):
    """Raised when a requested status transition is not legal."""


def can_transition(current: str, target: str) -> bool:
    return target in _TRANSITIONS.get(current, set())


class TaskManager:
    def __init__(
        self,
        settings: Settings,
        event_bus: EventBus,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
    ):
        self.settings = settings
        self.event_bus = event_bus
        self._session_factory = session_factory
        self._sem = asyncio.Semaphore(max(1, settings.max_concurrent_tasks))
        self._tasks: dict[str, asyncio.Task] = {}
        self._cancel_flags: set[str] = set()
        self._stopping = False

    def _factory(self) -> async_sessionmaker[AsyncSession]:
        return self._session_factory or get_session_factory()

    async def submit(self, task_id: str, *, resume: bool = False) -> None:
        """Schedule a task to run in the background; returns immediately."""
        if task_id in self._tasks:
            return
        bg = asyncio.create_task(self._run(task_id, resume=resume), name=f"task-{task_id}")
        self._tasks[task_id] = bg
        bg.add_done_callback(lambda _: self._tasks.pop(task_id, None))
        logger.info("task_queued", task_id=task_id)

    async def resume(self, task_id: str) -> None:
        """Explicitly claim an interrupted task after validating its checkpoint."""
        if not self.settings.checkpoint_persistent or task_id in self._tasks:
            raise ValueError("Persistent checkpoint required and task must not be active")
        async with self._factory()() as session:
            task = await session.get(Task, task_id)
            if task is None or task.status != "interrupted":
                raise ValueError("Only interrupted tasks may be resumed")
            svc = TaskService(self.settings)
            repo = await svc.repository_service.get(session, task.repository_id)
            if repo is None or repo.default_commit != task.base_commit:
                raise ValueError("Pinned repository version unavailable")
            agent = svc._get_agent()
            try:
                snapshot = await agent.asnapshot(task.thread_id)
                checkpoint_action(snapshot, task_id=task.id, base_commit=task.base_commit,
                                  repo_path=repo.workspace_path, goal=task.user_goal,
                                  mode="mock" if self.settings.is_mock_mode else "real")
            finally:
                await agent.aclose()
            claimed = await session.execute(update(Task).where(
                Task.id == task_id, Task.status == "interrupted"
            ).values(status="queued", finished_at=None, error_info=None))
            if getattr(claimed, "rowcount", 0) != 1:
                raise ValueError("Task state changed")
            await session.commit()
        await self.submit(task_id, resume=True)

    async def _run(self, task_id: str, *, resume: bool = False) -> None:
        async with self._sem:
            factory = self._factory()
            async with factory() as session:
                svc = TaskService(self.settings, event_bus=self.event_bus)
                task = await session.get(Task, task_id)
                if task is None:
                    logger.warning("task_missing", task_id=task_id)
                    return
                # created -> queued -> running. Commit each durable state so a
                # fresh session (GET /tasks, cancel, restart) observes it.
                if not resume and task.status == "created":
                    task.status = "queued"
                    await session.commit()
                if task.status != "queued":
                    return
                await self.event_bus.publish(task_id, "task_queued", status="queued",
                                             payload={"resume": resume})
                if task_id in self._cancel_flags:
                    await self._finalize_cancelled(session, task)
                    return
                if not can_transition(task.status, "running"):
                    logger.warning("task_bad_state", task_id=task_id, status=task.status)
                    return
                task.status = "running"
                await session.commit()
                try:
                    await self._execute(svc, session, task, resume=resume)
                except asyncio.CancelledError:
                    await session.rollback()
                    task = await session.get(Task, task_id)
                    if task is not None and not self._is_terminal(task.status):
                        if self._stopping and task_id not in self._cancel_flags:
                            task.status = "interrupted"
                            task.finished_at = datetime.now(timezone.utc)
                            task.error_info = "interrupted by service shutdown"
                            await session.commit()
                            await self.event_bus.publish(task_id, "task_interrupted",
                                                         status="interrupted")
                        else:
                            await self._finalize_cancelled(session, task)
                    raise
                except Exception as exc:  # noqa: BLE001 - boundary must not leak
                    logger.error("task_run_error", task_id=task_id, error=str(exc))
                    await session.rollback()
                    task = await session.get(Task, task_id)
                    if task is not None and not self._is_terminal(task.status):
                        task.status = "failed"
                        task.error_info = str(exc)[:2000]
                        task.finished_at = datetime.now(timezone.utc)
                        await session.commit()
                        await self.event_bus.publish(
                            task_id, "task_failed", status="failed",
                            payload={"error": str(exc)[:500]},
                        )

    async def _execute(self, svc: TaskService, session: AsyncSession, task: Task,
                       *, resume: bool = False) -> None:
        """Run the agent, then persist results unless the task was cancelled."""
        repo = await svc.repository_service.get(session, task.repository_id)
        if repo is None:
            raise ValueError("Repository not found")
        agent = svc._get_agent()
        try:
            action = "resume"
            snapshot = None
            if resume:
                snapshot = await agent.asnapshot(task.thread_id)
                action = checkpoint_action(
                    snapshot, task_id=task.id, base_commit=task.base_commit,
                    repo_path=repo.workspace_path, goal=task.user_goal,
                    mode="mock" if self.settings.is_mock_mode else "real",
                )
                await self.event_bus.publish(task.id, "task_resumed", status="running",
                                             payload={"checkpoint_action": action})
            if resume and action in {"restore_review", "restore_final"} and snapshot:
                # Never run the human-review node without an explicit approval.
                restored = dict(snapshot["values"])
                if action == "restore_review":
                    restored["task_status"] = "waiting_approval"
                out = {"result": restored}
            else:
                out = await agent.run(
                    task_id=task.id,
                    repo_path=repo.workspace_path,
                    base_commit=task.base_commit,
                    goal=task.user_goal,
                    thread_id=task.thread_id,
                    resume=resume,
                    emit_terminal=False,
                )
        finally:
            # Release the persistent checkpointer DB connection; otherwise
            # aiosqlite worker threads keep the process alive after shutdown.
            await agent.aclose()
        # A cancel request may have arrived while the agent was running.
        if task.id in self._cancel_flags:
            await self._finalize_cancelled(session, task)
            return
        result = out["result"]
        target = result.get("task_status", "completed")
        if not can_transition(task.status, target):
            target = "completed" if target not in _TERMINAL else target
        await svc.persist_result(session, task, result, status=target)
        await session.commit()
        # UI reads reports immediately after the final SSE event; publish only
        # after the report, tests and patches have committed.
        event_type = {
            "failed": "task_failed", "cancelled": "task_cancelled",
            "budget_exceeded": "task_budget_exceeded", "waiting_approval": "approval_required",
        }.get(target, "task_completed")
        await self.event_bus.publish(task.id, event_type, status=target,
                                     payload={"steps": task.step_count})
        logger.info("task_finished", task_id=task.id, status=task.status)

    @staticmethod
    def _is_terminal(status: str) -> bool:
        return status in _TERMINAL

    async def _finalize_cancelled(self, session: AsyncSession, task: Task) -> None:
        if can_transition(task.status, "cancelled"):
            task.status = "cancelled"
        task.finished_at = datetime.now(timezone.utc)
        task.error_info = "cancelled by user"
        await session.commit()
        self._cancel_flags.discard(task.id)
        await self.event_bus.publish(task.id, "task_cancelled", status="cancelled")
        logger.info("task_cancelled", task_id=task.id)

    async def cancel(self, task_id: str) -> bool:
        """Request cancellation. Returns False if task is terminal/unknown."""
        factory = self._factory()
        async with factory() as session:
            task = await session.get(Task, task_id)
            if task is None or self._is_terminal(task.status):
                return False
            bg = self._tasks.get(task_id)
            active = bg is not None and can_transition(task.status, "cancelling")
            if not active and not can_transition(task.status, "cancelled"):
                return False
            target = "cancelling" if active else "cancelled"
            values: dict[str, Any] = {"status": target}
            if not active:
                values["finished_at"] = datetime.now(timezone.utc)
            updated = await session.execute(update(Task).where(
                Task.id == task_id, Task.status == task.status
            ).values(**values))
            if getattr(updated, "rowcount", 0) != 1:
                await session.rollback()
                return False
            self._cancel_flags.add(task_id)
            await session.commit()
            if active and bg is not None:
                bg.cancel()
            else:
                self._cancel_flags.discard(task_id)
                await self.event_bus.publish(task_id, "task_cancelled", status="cancelled")
        return True

    async def reconcile_on_startup(self) -> int:
        """Mark orphaned non-terminal tasks from a prior process as interrupted."""
        factory = self._factory()
        interrupted: list[str] = []
        count = 0
        async with factory() as session:
            result = await session.execute(select(Task))
            for task in result.scalars().all():
                if (task.status in {"created", "queued", "running", "cancelling", "paused", "resuming"}
                        or (task.status == "waiting_approval" and not self.settings.checkpoint_persistent)):
                    task.status = "interrupted"
                    task.error_info = "interrupted by service restart"
                    task.finished_at = datetime.now(timezone.utc)
                    count += 1
                    interrupted.append(task.id)
            if count:
                await session.commit()
        for task_id in interrupted:
            await self.event_bus.publish(task_id, "task_interrupted", status="interrupted")
        if count:
            logger.info("tasks_reconciled", count=count)
        return count

    async def shutdown(self) -> None:
        """Stop in-flight workers; retain checkpoints for explicit recovery."""
        self._stopping = True
        for bg in list(self._tasks.values()):
            if not bg.done():
                bg.cancel()
        for bg in list(self._tasks.values()):
            try:
                await bg
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass

    def status(self, task_id: str) -> dict[str, Any]:
        bg = self._tasks.get(task_id)
        return {
            "task_id": task_id,
            "in_memory": bg is not None,
            "running": bool(bg and not bg.done()),
            "cancel_requested": task_id in self._cancel_flags,
        }
