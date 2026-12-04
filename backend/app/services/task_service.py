"""Task service: persists tasks, runs the agent, records events/test runs/patches."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.service import AgentService
from app.agent.events import EventBus
from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import content_hash
from app.models.entities import (
    Patch, PatchVerification, Task, TaskEvent, TestCase, TestRun,
)
from app.services.repository_service import RepositoryService

logger = get_logger("task_service")


class TaskService:
    def __init__(self, settings: Settings, event_bus: EventBus | None = None):
        self.settings = settings
        self.event_bus = event_bus
        self.repository_service = RepositoryService(settings)
        # One shared agent service (registry/indexes cached); in production this
        # would be a pool keyed by task.
        self._agent: AgentService | None = None

    def _get_agent(self) -> AgentService:
        if self._agent is None:
            self._agent = AgentService(self.settings, event_bus=self.event_bus)
        return self._agent

    async def create_task(
        self, session: AsyncSession, repository_id: str, goal: str, commit: str | None = None
    ) -> Task:
        repo = await self.repository_service.get(session, repository_id)
        if repo is None:
            raise ValueError(f"Repository not found: {repository_id}")
        base_commit = commit or repo.default_commit or "HEAD"
        thread_id = str(uuid.uuid4())
        task = Task(
            repository_id=repository_id,
            thread_id=thread_id,
            base_commit=base_commit,
            user_goal=goal,
            status="created",
            mode="mock" if self.settings.is_mock_mode else "real",
        )
        session.add(task)
        await session.flush()
        return task

    async def run_task(self, session: AsyncSession, task: Task) -> dict[str, Any]:
        repo = await self.repository_service.get(session, task.repository_id)
        if repo is None:
            raise ValueError("Repository not found")
        agent = self._get_agent()
        task.status = "running"
        await session.flush()

        out = await agent.run(
            task_id=task.id,
            repo_path=repo.workspace_path,
            base_commit=task.base_commit,
            goal=task.user_goal,
            thread_id=task.thread_id,
        )
        result = out["result"]

        # Persist final status/report.
        task.status = result.get("task_status", "completed")
        task.current_step = result.get("current_step")
        task.step_count = result.get("step_count", 0)
        task.token_usage = result.get("token_usage", 0)
        task.error_info = result.get("error_info")
        task.final_report = result.get("final_report")
        task.finished_at = datetime.now(timezone.utc)
        await session.flush()

        # Record structured events from tool calls/results.
        for i, call in enumerate(result.get("tool_calls") or []):
            results = result.get("tool_results") or []
            res = results[i] if i < len(results) else {}
            event = TaskEvent(
                task_id=task.id,
                event_id=content_hash(f"{task.id}-event-{i}")[:16],
                graph_node="execute_tool",
                action_type="tool_call",
                tool_name=call.get("tool"),
                duration_ms=int(res.get("duration_ms") or 0),
                status="ok" if res.get("success") else "error",
                payload={"arguments": call.get("arguments", {})},
            )
            session.add(event)

        # Persist baseline test run.
        baseline = result.get("baseline_tests")
        if baseline:
            run = TestRun(
                task_id=task.id,
                commit_sha=task.base_commit,
                phase="baseline",
                command="pytest (docker sandbox)",
                exit_code=baseline.get("exit_code"),
                collected=baseline.get("collected", 0),
                passed=baseline.get("passed", 0),
                failed=baseline.get("failed", 0),
                skipped=baseline.get("skipped", 0),
            )
            session.add(run)
            await session.flush()
            for case in baseline.get("cases", []):
                session.add(TestCase(
                    run_id=run.id,
                    nodeid=case.get("nodeid", ""),
                    outcome=case.get("outcome", "error"),
                    message=case.get("message"),
                    traceback_text=case.get("traceback_text"),
                    origin="original",
                ))

        # Persist candidate patches (never marked verified unless verification passed).
        for p in result.get("patch_history") or []:
            patch = Patch(
                task_id=task.id,
                base_commit=task.base_commit,
                patch_hash=p.get("patch_hash", ""),
                unified_diff=p.get("unified_diff", ""),
                rationale=p.get("rationale"),
                status="candidate",
                verified=False,
            )
            session.add(patch)
            await session.flush()
            for v in result.get("verification_results") or []:
                session.add(PatchVerification(
                    patch_id=patch.id,
                    check_name="aggregate",
                    passed=bool(v.get("passed")),
                    detail=json.dumps(v.get("checks", []), ensure_ascii=False)[:2000],
                ))

        await session.flush()
        logger.info("task_completed", task_id=task.id, status=task.status)
        return {
            "task_id": task.id,
            "status": task.status,
            "mode": out["mode"],
            "steps": task.step_count,
            "final_report": task.final_report,
            "thread_id": task.thread_id,
        }

    async def get(self, session: AsyncSession, task_id: str) -> Task | None:
        result = await session.execute(select(Task).where(Task.id == task_id))
        return result.scalar_one_or_none()

    async def list_all(self, session: AsyncSession) -> list[Task]:
        result = await session.execute(select(Task).order_by(Task.created_at.desc()))
        return list(result.scalars().all())
