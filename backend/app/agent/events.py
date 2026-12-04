"""In-process event bus for real-time Agent execution traces (SSE).

The optional SQLite journal persists the complete SSE event stream; the bus provides
real-time fan-out to SSE subscribers with monotonic sequence numbers, replay
(last-event-id cursor), heartbeat support and output truncation/redaction.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from app.core.logging import get_logger
from app.agent.event_store import EventStore

logger = get_logger("events")


@dataclass
class AgentEvent:
    event_id: str
    sequence: int
    task_id: str
    timestamp: str
    event_type: str
    node: str = ""
    tool: str = ""
    status: str = ""
    duration_ms: int = 0
    payload: dict[str, Any] = field(default_factory=dict)

    def to_sse(self) -> str:
        """Serialize to an SSE frame (data line)."""
        import json
        return f"id: {self.sequence}\ndata: {json.dumps(asdict(self), ensure_ascii=False, default=str)}\n\n"


_SENSITIVE_KEYS = {"api_key", "token", "secret", "password", "authorization"}


def _redact(value: Any, depth: int = 0) -> Any:
    """Recursively redact sensitive keys and truncate large payloads."""
    if depth > 4:
        return "...(truncated)"
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if str(k).lower() in _SENSITIVE_KEYS:
                out[k] = "***REDACTED***"
            else:
                out[k] = _redact(v, depth + 1)
        return out
    if isinstance(value, list):
        return [_redact(v, depth + 1) for v in value[:50]]
    if isinstance(value, str):
        from app.core.security import redact
        safe = redact(value)
        return safe[:4000] + "...(truncated)" if len(safe) > 4000 else safe
    return value


class EventBus:
    """Per-task event store + subscriber fan-out.

    One bus instance is shared process-wide (held by AgentService / app state).
    Subscribers get historical events after a cursor plus all future events.
    """

    def __init__(self, store: EventStore | None = None):
        self._store = store
        self._events: dict[str, list[AgentEvent]] = defaultdict(list)
        self._subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self._lock = asyncio.Lock()
        self._persist_hook: Callable[[AgentEvent], None] | None = None

    def bind_store(self, store: EventStore | None) -> None:
        """Bind a fresh journal at application startup, before accepting requests."""
        self._store = store
        self._events.clear()
        self._subscribers.clear()

    def set_persist_hook(self, hook: Callable[[AgentEvent], None]) -> None:
        """Register a callback to persist each event (e.g. into task_events)."""
        self._persist_hook = hook

    async def publish(
        self,
        task_id: str,
        event_type: str,
        *,
        node: str = "",
        tool: str = "",
        status: str = "",
        duration_ms: int = 0,
        payload: dict[str, Any] | None = None,
    ) -> AgentEvent:
        async with self._lock:
            seq = len(self._events[task_id]) + 1
            ev = AgentEvent(
                event_id=f"{task_id}-{seq:06d}",
                sequence=seq,
                task_id=task_id,
                timestamp=datetime.now(timezone.utc).isoformat(),
                event_type=event_type,
                node=node,
                tool=tool,
                status=status,
                duration_ms=duration_ms,
                payload=_redact(payload or {}),
            )
            if self._store is not None:
                # Commit before fan-out so an acknowledged cursor is replayable.
                ev = AgentEvent(**self._store.append(asdict(ev)))
            else:
                self._events[task_id].append(ev)
            for q in self._subscribers[task_id]:
                q.put_nowait(ev)
        if self._persist_hook:
            try:
                self._persist_hook(ev)
            except Exception as exc:  # pragma: no cover - persistence must not break streaming
                logger.warning("event_persist_failed", error=str(exc))
        return ev

    def history(self, task_id: str, after_sequence: int = 0) -> list[AgentEvent]:
        if self._store is not None:
            return [AgentEvent(**item) for item in self._store.history(task_id, after_sequence)]
        return [e for e in self._events.get(task_id, []) if e.sequence > after_sequence]

    async def subscribe(self, task_id: str, after_sequence: int = 0) -> asyncio.Queue:
        """Create a subscriber queue, first seeded with replayable history."""
        q: asyncio.Queue = asyncio.Queue()
        async with self._lock:
            for ev in self.history(task_id, after_sequence):
                q.put_nowait(ev)
            self._subscribers[task_id].add(q)
        return q

    async def unsubscribe(self, task_id: str, q: asyncio.Queue) -> None:
        async with self._lock:
            self._subscribers[task_id].discard(q)

    def is_terminal(self, event_type: str) -> bool:
        return event_type in {
            "task_completed", "task_failed", "task_cancelled", "task_budget_exceeded",
            "approval_required", "task_interrupted",
        }
