"""FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
import asyncio

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.agent.events import EventBus
from app.agent.event_store import EventStore
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import create_all, dispose_engine, get_session, init_db
from app.repositories.importer import ImportError_
from app.schemas.common import (
    HealthResponse, PatchOut, RepositoryCreate, RepositoryOut, TaskCreate, TaskOut,
)
from app.services.repository_service import RepositoryService
from app.services.task_service import TaskService
from app.services.task_manager import TaskManager
from app.services.memory_service import remember_review
from app.models.entities import Approval, Patch, Task
from sqlalchemy import select, update
from app.workspace_api import router as workspace_router

logger = get_logger("main")

# Process-wide in-memory event bus for real-time SSE task traces. Events are
# also persisted to the task_events table by TaskService for replay.
EVENT_BUS = EventBus()
# Bound to app.state in lifespan; keeps background Agent runs and their state.
TASK_MANAGER: TaskManager | None = None


def _get_task_manager(settings: Settings | None = None) -> TaskManager:
    """Return the process-wide manager, lazily creating it if lifespan did not
    run (e.g. ASGITransport tests). Guarded by the GIL for single assignment."""
    global TASK_MANAGER
    if TASK_MANAGER is None:
        TASK_MANAGER = TaskManager(settings or get_settings(), EVENT_BUS)
    return TASK_MANAGER


def _docker_available() -> bool:
    import shutil
    import subprocess

    if shutil.which("docker") is None:
        return False
    try:
        return subprocess.run(
            ["docker", "info"], capture_output=True, timeout=10
        ).returncode == 0
    except Exception:
        return False


@asynccontextmanager
async def lifespan(app: FastAPI):
    global TASK_MANAGER
    settings = get_settings()
    configure_logging()
    init_db(settings)
    await create_all()
    EVENT_BUS.bind_store(EventStore(settings.data_dir / "event-journal.sqlite"))
    TASK_MANAGER = TaskManager(settings, EVENT_BUS)
    reconciled = await TASK_MANAGER.reconcile_on_startup()
    logger.info("app_started", version=__version__,
                mode="mock" if settings.is_mock_mode else "real",
                reconciled_tasks=reconciled)
    try:
        yield
    finally:
        if TASK_MANAGER is not None:
            await TASK_MANAGER.shutdown()
        TASK_MANAGER = None
        EVENT_BUS.bind_store(None)
        await dispose_engine()
        logger.info("app_stopped")


app = FastAPI(
    title="DevGuard-Agent API",
    version=__version__,
    description="Autonomous Software Testing and Bug Repair Agent",
    lifespan=lifespan,
)


app.include_router(workspace_router)


@app.get("/api/v1/health", response_model=HealthResponse)
async def health(settings: Settings = Depends(get_settings)):
    from sqlalchemy import text

    db_ok = False
    try:
        async for session in get_session():
            await session.execute(text("SELECT 1"))
            db_ok = True
            break
    except Exception:
        db_ok = False
    return HealthResponse(
        status="ok",
        version=__version__,
        mode="mock" if settings.llm_provider == "scripted" else "real",
        provider_mode=settings.provider_mode,
        docker_available=_docker_available(),
        database_ok=db_ok,
    )


@app.post("/api/v1/repositories", response_model=RepositoryOut, status_code=status.HTTP_201_CREATED)
async def create_repository(
    payload: RepositoryCreate,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    service = RepositoryService(settings)
    try:
        repo = await service.import_repository(
            session, payload.name, payload.source_type, payload.source_uri, payload.commit
        )
    except ImportError_ as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return repo


@app.get("/api/v1/repositories", response_model=list[RepositoryOut])
async def list_repositories(
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    return await RepositoryService(settings).list_all(session)


@app.get("/api/v1/repositories/{repo_id}/tree")
async def repository_tree(
    repo_id: str,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    service = RepositoryService(settings)
    repo = await service.get(session, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found")
    return {"repository_id": repo_id, "files": service.tree(repo)}


@app.get("/api/v1/repositories/{repo_id}/summary")
async def repository_summary(
    repo_id: str,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    service = RepositoryService(settings)
    repo = await service.get(session, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found")
    return service.inspect(repo)


@app.post("/api/v1/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: TaskCreate,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    service = TaskService(settings, event_bus=EVENT_BUS)
    try:
        task = await service.create_task(
            session, payload.repository_id, payload.goal, payload.commit
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    # Commit before scheduling: the background task uses a separate session
    # and must be able to read this row immediately (no flush/commit race).
    await session.commit()
    # Return immediately with status=created; the Agent runs in a bounded
    # background task so SSE subscribers observe live node/tool events.
    manager = _get_task_manager(settings)
    await manager.submit(task.id)
    await session.refresh(task)
    return task


@app.post("/api/v1/tasks/{task_id}/cancel")
async def cancel_task(task_id: str):
    """Request cancellation of a running/queued task (never applies patches)."""
    ok = await _get_task_manager().cancel(task_id)
    if not ok:
        raise HTTPException(status_code=409, detail="Task is terminal or unknown")
    return {"task_id": task_id, "cancel_requested": True}


@app.post("/api/v1/tasks/{task_id}/resume")
async def resume_task(task_id: str):
    """Resume only an identity-checked checkpoint at a safe boundary."""
    try:
        await _get_task_manager().resume(task_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"task_id": task_id, "resume_requested": True}


@app.get("/api/v1/tasks/{task_id}/runtime")
async def task_runtime(task_id: str):
    """In-process runtime status of a task (for UI/debug)."""
    return _get_task_manager().status(task_id)


@app.get("/api/v1/tasks", response_model=list[TaskOut])
async def list_tasks(
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    return await TaskService(settings).list_all(session)


@app.get("/api/v1/tasks/{task_id}", response_model=TaskOut)
async def get_task(
    task_id: str,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    task = await TaskService(settings).get(session, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.get("/api/v1/tasks/{task_id}/report")
async def task_report(
    task_id: str,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    task = await TaskService(settings).get(session, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    import json as _json
    return {
        "task_id": task.id,
        "status": task.status,
        "mode": task.mode,
        "final_report": _json.loads(task.final_report) if task.final_report else None,
    }


@app.get("/api/v1/tasks/{task_id}/patches", response_model=list[PatchOut])
async def task_patches(
    task_id: str,
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(select(Patch).where(Patch.task_id == task_id))
    return list(result.scalars().all())


@app.post("/api/v1/patches/{patch_id}/approve")
async def approve_patch(
    patch_id: str,
    decision: str = "accept",
    note: str | None = None,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    result = await session.execute(select(Patch).where(Patch.id == patch_id))
    patch = result.scalar_one_or_none()
    if patch is None:
        raise HTTPException(status_code=404, detail="Patch not found")
    if decision not in {"accept", "reject"}:
        raise HTTPException(status_code=422, detail="Unsupported review decision")
    if patch.status in {"accepted", "rejected"}:
        raise HTTPException(status_code=409, detail="Patch has already been reviewed")
    if decision == "accept" and (not patch.verified or not patch.unified_diff.strip()):
        raise HTTPException(status_code=409, detail="Unverified or empty patch cannot be accepted")
    task = await session.get(Task, patch.task_id)
    if task is None or task.status != "waiting_approval":
        raise HTTPException(409, "Task is not awaiting approval")
    from app.core.security import content_hash
    if (task.base_commit != patch.base_commit
            or content_hash(patch.unified_diff)[:16] != patch.patch_hash):
        raise HTTPException(409, "Patch hash or base commit mismatch")
    if not patch.verified:
        raise HTTPException(409, "Only the current verified candidate can be reviewed")
    # Atomic claim in the application DB. Competing review/cancel requests
    # cannot both transition this waiting task. No target repository writeback.
    claimed = await session.execute(update(Task).where(
        Task.id == task.id, Task.status == "waiting_approval"
    ).values(status="running"))
    if getattr(claimed, "rowcount", 0) != 1:
        raise HTTPException(409, "Task state changed during review")
    from app.agent.service import AgentService
    from datetime import datetime, timezone
    agent = AgentService(settings)
    try:
        result_state = await agent.approve(
            task.thread_id, "approved" if decision == "accept" else "rejected",
            task_id=task.id, base_commit=task.base_commit, patch_hash=patch.patch_hash,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        await agent.aclose()
    task.status = result_state["task_status"]
    task.current_step = result_state.get("current_step")
    task.step_count = result_state.get("step_count", task.step_count)
    task.final_report = result_state.get("final_report")
    task.finished_at = datetime.now(timezone.utc)
    session.add(Approval(patch_id=patch.id, patch_hash=patch.patch_hash,
                         decision=decision, note=note))
    patch.status = "accepted" if decision == "accept" else "rejected"
    await remember_review(session, task, patch, decision)
    await session.commit()
    await EVENT_BUS.publish(task.id, "task_completed", status=task.status,
                            payload={"decision": decision, "patch_hash": patch.patch_hash})
    return {"patch_id": patch.id, "decision": decision, "patch_hash": patch.patch_hash,
            "task_status": task.status}


@app.get("/api/v1/tasks/{task_id}/events")
async def task_events_stream(
    task_id: str,
    request: Request,
    last_event_id: int = 0,
):
    """SSE stream of real-time Agent execution events.

    Replays events after ``last_event_id`` (Last-Event-ID cursor) then streams
    live events. Sends heartbeat comments every 15s. Closes on terminal events.
    The standard ``Last-Event-ID`` request header takes precedence over the
    query parameter, so native EventSource reconnects resume without gaps.
    """
    header_cursor = request.headers.get("last-event-id")
    if header_cursor and header_cursor.isdigit():
        last_event_id = int(header_cursor)
    queue = await EVENT_BUS.subscribe(task_id, after_sequence=last_event_id)

    async def generator():
        try:
            yield ": connected\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                yield ev.to_sse()
                if EVENT_BUS.is_terminal(ev.event_type):
                    break
        finally:
            await EVENT_BUS.unsubscribe(task_id, queue)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@app.get("/api/v1/tasks/{task_id}/events/history")
async def task_events_history(task_id: str, last_event_id: int = 0):
    """Historical events after a cursor (for reconnect without SSE gaps)."""
    events = EVENT_BUS.history(task_id, after_sequence=last_event_id)
    return [
        {
            "event_id": e.event_id, "sequence": e.sequence, "task_id": e.task_id,
            "timestamp": e.timestamp, "event_type": e.event_type, "node": e.node,
            "tool": e.tool, "status": e.status, "duration_ms": e.duration_ms,
            "payload": e.payload,
        }
        for e in events
    ]
