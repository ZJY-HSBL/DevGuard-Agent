"""Tests for real-time SSE event stream (audit gap #13)."""

from __future__ import annotations

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from app.agent.events import EventBus
from app.core.config import Settings
from app.db.session import create_all, dispose_engine, init_db
from app.main import EVENT_BUS, app


@pytest.mark.asyncio
async def test_event_bus_publish_subscribe_replay():
    bus = EventBus()
    await bus.publish("t1", "task_started", status="running", payload={"goal": "x"})
    await bus.publish("t1", "node_completed", node="plan_task", status="ok")
    await bus.publish("t1", "tool_completed", node="execute_tool", tool="search_code",
                      status="ok", payload={"api_key": "SECRET", "tool": "search_code"})

    history = bus.history("t1")
    assert [e.sequence for e in history] == [1, 2, 3]
    # Sensitive payload redacted.
    assert history[2].payload["api_key"] == "***REDACTED***"
    # Replay after cursor.
    assert [e.sequence for e in bus.history("t1", after_sequence=1)] == [2, 3]
    # Subscriber is seeded with history.
    q = await bus.subscribe("t1", after_sequence=2)
    assert q.qsize() == 1
    await bus.unsubscribe("t1", q)


@pytest.mark.asyncio
async def test_sse_endpoint_streams_live_events(tmp_path):
    """SSE endpoint delivers a published event to a connected subscriber."""
    s = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path}/sse.db",
        data_dir=str(tmp_path),
    )
    init_db(s)
    await create_all()

    # Clear any events for this task from a prior run.
    EVENT_BUS.history("sse-task-1")

    async def publish_later():
        await asyncio.sleep(0.3)
        await EVENT_BUS.publish("sse-task-1", "task_completed", status="completed",
                                payload={"steps": 3})

    publisher = asyncio.create_task(publish_later())
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://t", timeout=10
    ) as client:
        async with client.stream("GET", "/api/v1/tasks/sse-task-1/events") as resp:
            assert resp.status_code == 200
            assert "text/event-stream" in resp.headers["content-type"]
            body = ""
            async for chunk in resp.aiter_text():
                body += chunk
                if "task_completed" in body:
                    break
    await publisher
    assert "task_completed" in body
    assert "sse-task-1" in body
    await dispose_engine()
