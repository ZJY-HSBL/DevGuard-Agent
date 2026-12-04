"""Durable, single-node SSE journal. No model or target code is executed."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any


class EventStore:
    """Append-only per-task cursors, allocated in a SQLite transaction.

    The journal is separate from the application DB to avoid locking the task
    transaction while events are emitted. Only the sanitized event is stored.
    """

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn, conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS event_journal (
                task_id TEXT NOT NULL, sequence INTEGER NOT NULL,
                body TEXT NOT NULL, PRIMARY KEY(task_id, sequence))""")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=5)

    def append(self, event: dict[str, Any]) -> dict[str, Any]:
        task_id = str(event["task_id"])
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT COALESCE(MAX(sequence), 0) FROM event_journal WHERE task_id = ?",
                (task_id,),
            ).fetchone()
            sequence = int(row[0]) + 1 if row else 1
            item = dict(event, sequence=sequence, event_id=f"{task_id}-{sequence:06d}")
            conn.execute(
                "INSERT INTO event_journal VALUES (?, ?, ?)",
                (task_id, sequence, json.dumps(item, ensure_ascii=False, default=str)),
            )
        return item

    def history(self, task_id: str, after: int = 0) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT body FROM event_journal WHERE task_id = ? AND sequence > ? "
                "ORDER BY sequence", (task_id, after),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]
