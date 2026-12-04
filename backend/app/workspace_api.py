"""Read-only workspace projections and the bundled demo importer.

The UI does not fabricate metrics when execution evidence is absent. All
operations remain scoped to the local single-user backend.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings, get_settings
from app.core.security import PathPolicy, SecurityError, redact
from app.db.session import get_session
from app.models.entities import Repository, Task, TestRun
from app.repositories.importer import ImportError_
from app.schemas.common import RepositoryOut
from app.services.repository_service import RepositoryService
from app.services.memory_service import review_memory

router = APIRouter(prefix="/api/v1", tags=["workspace"])
PROJECT_ROOT = Path(__file__).resolve().parents[2]


@router.post("/repositories/demo", response_model=RepositoryOut)
async def import_demo_repository(
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Repository:
    """Import bundled fixture, not an external repository or model."""
    source = PROJECT_ROOT / "examples" / "buggy_projects" / "calculator_repair"
    if not source.is_dir():
        raise HTTPException(404, "Bundled calculator fixture is unavailable")
    existing = await session.execute(select(Repository).where(
        Repository.source_uri == str(source.resolve()), Repository.name == "Calculator repair demo"
    ))
    for repo in existing.scalars().all():
        if Path(repo.workspace_path).is_dir():
            return repo
    try:
        return await RepositoryService(settings).import_repository(
            session, "Calculator repair demo", "local", str(source)
        )
    except ImportError_ as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/repositories/{repo_id}/file")
async def read_repository_file(
    repo_id: str, path: str,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = RepositoryService(settings)
    repo = await service.get(session, repo_id)
    if repo is None:
        raise HTTPException(404, "Repository not found")
    # Only Python files present in the imported structural inventory are exposed.
    # Resolve first to reject symlinks, traversals and out-of-scope files.
    try:
        policy = PathPolicy(workspace=Path(repo.workspace_path))
        target = policy.resolve_safe(path)
        if target.suffix != ".py" or any(p.startswith(".") for p in Path(path).parts):
            raise SecurityError("Only inventoried Python source is available")
        if path not in {f["path"] for f in service.tree(repo)}:
            raise SecurityError("File is not in the source inventory")
        content = redact(policy.read_text(path, max_bytes=200_000))
    except (SecurityError, OSError, ValueError) as exc:
        raise HTTPException(400, "Source path unavailable or outside allowed scope") from exc
    return {"path": path, "content": content, "line_count": len(content.splitlines())}


@router.get("/tasks/{task_id}/tests")
async def task_tests(task_id: str, session: AsyncSession = Depends(get_session)) -> list[dict]:
    if await session.get(Task, task_id) is None:
        raise HTTPException(404, "Task not found")
    result = await session.execute(select(TestRun).where(TestRun.task_id == task_id)
                                   .options(selectinload(TestRun.test_cases))
                                   .order_by(TestRun.created_at))
    return [{
        "id": run.id, "phase": run.phase, "exit_code": run.exit_code,
        "collected": run.collected, "passed": run.passed, "failed": run.failed,
        "skipped": run.skipped, "duration_ms": run.duration_ms,
        "cases": [{"nodeid": case.nodeid, "outcome": case.outcome,
                   "message": redact(case.message or "")[:8000],
                   "traceback_text": redact(case.traceback_text or "")[:16000]}
                  for case in run.test_cases],
    } for run in result.scalars().all()]


@router.get("/settings/runtime")
async def runtime_settings(settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    # Never return API key, raw URL (may contain credentials), or environment.
    return {
        "provider_mode": settings.provider_mode, "provider": settings.llm_provider,
        "model": "scripted-mock" if settings.llm_provider == "scripted" else settings.llm_model,
        "configured": settings.llm_provider != "scripted" and not settings.is_mock_mode
                      and bool(settings.llm_base_url),
        "timeout_seconds": settings.llm_timeout_seconds,
        "retrieval_top_k": settings.retrieval_top_k,
        "embedding_model": settings.embedding_model,
        "embedding_enabled": settings.embedding_enabled,
        "max_agent_steps": settings.max_agent_steps, "max_tool_calls": settings.max_tool_calls,
        "max_patch_attempts": settings.max_patch_attempts,
        "task_timeout_seconds": settings.task_timeout_seconds,
        "token_budget": settings.token_budget,
        "checkpoint_persistent": settings.checkpoint_persistent,
    }


@router.get("/benchmarks/runs")
async def benchmark_runs() -> list[dict[str, Any]]:
    """Read previously recorded stub runs; never execute the evaluator via UI."""
    root = PROJECT_ROOT / "benchmarks" / "results"
    runs: list[dict[str, Any]] = []
    for folder in sorted(root.iterdir()) if root.is_dir() else []:
        if folder.is_symlink() or not folder.is_dir():
            continue
        try:
            config = json.loads(PathPolicy(workspace=folder).read_text("config.json", 100_000))
            summary = json.loads(PathPolicy(workspace=folder).read_text("summary.json", 500_000))
            if not isinstance(config, dict) or not isinstance(summary, dict):
                continue
            mode = str(config.get("mode", "unknown"))
            # This release has no true-model benchmark UI or execution capability.
            if "stub" not in mode.lower():
                continue
            fields = ("tasks", "repair_success_rate", "top1_accuracy", "mrr", "avg_tool_calls")
            metrics = {name: {key: row[key] for key in fields}
                       for name, row in summary.items() if isinstance(row, dict)
                       and all(isinstance(row.get(key), (int, float)) for key in fields)}
            runs.append({"id": folder.name, "mode": mode, "metrics": metrics})
        except (OSError, ValueError, SecurityError):
            continue
    return runs


@router.get("/repositories/{repo_id}/memory")
async def repository_memory(repo_id: str, session: AsyncSession = Depends(get_session)) -> list[dict]:
    repo = await session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(404, "Repository not found")
    return await review_memory(session, repo_id, repo.default_commit or "HEAD")


@router.get("/benchmarks/catalog")
async def benchmark_catalog() -> dict[str, Any]:
    """Read public task descriptions only, without loading hidden manifests."""
    methods = ["direct_llm", "react", "plan_execute", "react_rag", "ours"]
    datasets = []
    for split in ("dev", "test"):
        folder = PROJECT_ROOT / "benchmarks" / "datasets" / split
        tasks = []
        for path in sorted(folder.glob("*.json")):
            if path.is_symlink():
                continue
            visible = json.loads(path.read_text(encoding="utf-8"))["visible"]
            tasks.append({key: visible[key] for key in ("task_id", "bug_type", "difficulty")})
        datasets.append({"split": split, "count": len(tasks), "tasks": tasks})
    return {"mode": "stub", "methods": methods, "datasets": datasets,
            "real_model_enabled": False, "execution": "docker_only_cli"}
