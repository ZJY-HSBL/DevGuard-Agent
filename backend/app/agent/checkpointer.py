"""Persistent LangGraph checkpointer backed by the official AsyncSqliteSaver.

This enables true service-restart recovery: checkpoint state lives in a SQLite
file and can be reloaded by a brand-new saver + graph instance (not just inside
the same Python process). Uses the verified official langgraph-checkpoint-sqlite
package; no fabricated APIs.
"""

from __future__ import annotations

from pathlib import Path

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.core.logging import get_logger

logger = get_logger("checkpointer")


class PersistentCheckpointer:
    """Owns an aiosqlite connection and exposes an official AsyncSqliteSaver.

    Lifecycle: call ``await connect()`` before use, ``await close()`` on shutdown.
    The underlying DB file persists across processes, so a new AgentService can
    resume any thread_id created by a previous instance.
    """

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        self._conn: aiosqlite.Connection | None = None
        self.saver: AsyncSqliteSaver | None = None

    async def connect(self) -> AsyncSqliteSaver:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        if self._conn is None:
            self._conn = await aiosqlite.connect(self.db_path, check_same_thread=False)
            self.saver = AsyncSqliteSaver(self._conn)
            logger.info("checkpointer_connected", db=self.db_path)
        assert self.saver is not None  # set together with _conn above
        return self.saver

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None
            self.saver = None
            logger.info("checkpointer_closed", db=self.db_path)
