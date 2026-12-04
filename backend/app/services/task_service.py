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
from app.core.security import content_hash, redact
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
        if self.settings.llm_provider != "scripted" and (
            self.settings.is_mock_mode or not self.settings.llm_base_url
        ):
            raise ValueError("Selected model provider is not configured; no silent mock fallback")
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

        await self.persist_result(session, task, result)
        logger.info("task_completed", task_id=task.id, status=task.status)
        return {
            "task_id": task.id, "status": task.status, "mode": out["mode"],
            "steps": task.step_count, "final_report": task.final_report, "thread_id": task.thread_id,
        }

    async def persist_result(
        self, session: AsyncSession, task: Task, result: dict[str, Any],
        *, status: str | None = None,
    ) -> None:
        """Shared result persistence for CLI and the asynchronous Web worker."""
        # Persist final status/report.
        task.status = status or result.get("task_status", "completed")
        task.current_step = result.get("current_step")
        task.step_count = result.get("step_count", 0)
        task.token_usage = result.get("token_usage", 0)
        task.error_info = result.get("error_info")
        task.final_report = result.get("final_report")
        task.finished_at = (None if task.status == "waiting_approval"
                            else datetime.now(timezone.utc))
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

        # Persist actual baseline and regression runs, never inferred pass counts.
        runs: list[tuple[str, dict[str, Any]]] = []
        baseline = result.get("baseline_tests")
        if baseline:
            runs.append(("baseline", baseline))
        for evidence in result.get("verification_results") or []:
            after = evidence.get("after")
            if isinstance(after, dict) and evidence.get("engine_invoked"):
                runs.append(("regression", after))
        for phase, data in runs:
            run = TestRun(
                task_id=task.id, commit_sha=task.base_commit, phase=phase,
                command="pytest (docker sandbox)", exit_code=data.get("exit_code"),
                collected=data.get("collected", 0), passed=data.get("passed", 0),
                failed=data.get("failed", 0), skipped=data.get("skipped", 0),
                duration_ms=data.get("duration_ms"),
            )
            session.add(run)
            await session.flush()
            for case in data.get("cases", []):
                session.add(TestCase(
                    run_id=run.id, nodeid=case.get("nodeid", ""),
                    outcome=case.get("outcome", "error"),
                    message=redact(str(case.get("message") or "")),
                    traceback_text=redact(str(case.get("traceback_text") or "")),
                    duration_ms=case.get("duration_ms"), origin="original",
                ))

        # Persist each candidate with its own verification evidence. Older
        # checkpoints without hash attribution are conservatively unverified.
        verifications = result.get("verification_results") or []
        seen_hashes: set[str] = set()
        for candidate in result.get("patch_history") or []:
            diff = candidate.get("unified_diff", "")
            patch_hash = candidate.get("patch_hash") or content_hash(diff)[:16]
            if patch_hash in seen_hashes:
                continue
            seen_hashes.add(patch_hash)
            evidence = [v for v in verifications if v.get("patch_hash") == patch_hash]
            verified = bool(diff.strip() and evidence and evidence[-1].get("passed")
                            and evidence[-1].get("engine_invoked"))
            patch = Patch(
                task_id=task.id, base_commit=task.base_commit, patch_hash=patch_hash,
                unified_diff=diff, rationale=candidate.get("rationale"),
                status="verified" if verified else "candidate", verified=verified,
            )
            session.add(patch)
            await session.flush()
            for v in evidence:
                session.add(PatchVerification(
                    patch_id=patch.id, check_name="aggregate", passed=bool(v.get("passed")),
                    detail=redact(json.dumps(v.get("checks", []), ensure_ascii=False))[:8000],
                ))
        await session.flush()

    async def get(self, session: AsyncSession, task_id: str) -> Task | None:
        result = await session.execute(select(Task).where(Task.id == task_id))
        return result.scalar_one_or_none()

    async def list_all(self, session: AsyncSession) -> list[Task]:
        result = await session.execute(select(Task).order_by(Task.created_at.desc()))
        return list(result.scalars().all())
