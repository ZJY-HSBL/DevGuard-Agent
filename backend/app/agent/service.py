"""Agent execution service: run graph, capture events, support resume.

Uses a persistent SQLite checkpointer by default so task state survives a
service restart. Falls back to in-memory when checkpoint_persistent=False.
"""

from __future__ import annotations

import time
import uuid
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError

from app.agent.checkpointer import PersistentCheckpointer
from app.agent.events import EventBus
from app.agent.graph.builder import build_agent_graph
from app.core.config import Settings
from app.core.logging import get_logger
from app.providers.factory import build_provider
from app.tools.builtin import build_registry
from app.testing.runner import TestRunner
from app.repair.patch_engine import PatchEngine
from app.repair.verifier import PatchVerifier
from app.services.retrieval_service import RetrievalService

logger = get_logger("agent_service")


class AgentService:
    def __init__(self, settings: Settings, event_bus: EventBus | None = None):
        self.settings = settings
        self.event_bus = event_bus
        self.provider = build_provider(settings)
        self.test_runner = TestRunner(settings)
        self.retrieval_service = RetrievalService(settings)
        self.registry = build_registry(settings, self.test_runner, self.retrieval_service)
        self.patch_engine = PatchEngine(settings)
        self.patch_verifier = PatchVerifier(settings, self.test_runner, self.patch_engine)
        self.event_sinks: list = []

        self._ready = False
        self._persistent: PersistentCheckpointer | None = None
        if settings.checkpoint_persistent:
            db = settings.checkpoint_db or str(settings.data_dir / "checkpoints.sqlite")
            self._persistent = PersistentCheckpointer(db)
        self.checkpointer: Any = None  # set in _ensure_ready
        self.graph: Any = None  # CompiledStateGraph; complex generic type

    async def _ensure_ready(self) -> None:
        """Lazily establish the checkpointer connection and compile the graph."""
        if self._ready:
            return
        if self._persistent is not None:
            self.checkpointer = await self._persistent.connect()
        else:
            self.checkpointer = InMemorySaver()
        self.graph = build_agent_graph(
            self.settings, self.provider, self.registry, self.checkpointer,
            patch_engine=self.patch_engine, patch_verifier=self.patch_verifier,
        )
        self._ready = True

    async def aclose(self) -> None:
        """Close provider/checkpointer resources. Safe to call multiple times."""
        closer = getattr(self.provider, "aclose", None)
        if callable(closer):
            try:
                await closer()
            except Exception as exc:  # pragma: no cover - best-effort cleanup
                logger.warning("provider_close_failed", error=str(exc))
        if self._persistent is not None:
            await self._persistent.close()
        self._ready = False
        self.graph = None

    def _initial_state(self, task_id: str, thread_id: str, repo_path: str,
                       base_commit: str, goal: str) -> dict[str, Any]:
        return {
            "task_id": task_id,
            "thread_id": thread_id,
            "repo_path": repo_path,
            "base_commit": base_commit,
            "user_goal": goal,
            "task_status": "running",
        }

    async def run(
        self,
        task_id: str,
        repo_path: str,
        base_commit: str,
        goal: str,
        thread_id: str | None = None,
        resume: bool = False,
        emit_terminal: bool = True,
    ) -> dict[str, Any]:
        await self._ensure_ready()
        thread = thread_id or str(uuid.uuid4())
        config = {
            "configurable": {"thread_id": thread},
            "recursion_limit": self.settings.max_agent_steps * 2,
        }
        state_input = None if resume else self._initial_state(
            task_id, thread, repo_path, base_commit, goal
        )
        start = time.monotonic()
        bus = self.event_bus

        async def emit(etype, **kw):
            if bus is not None:
                await bus.publish(task_id or thread, etype, **kw)

        if not resume:
            await emit("task_started", status="running",
                       payload={"goal": goal, "thread_id": thread})
        try:
            if bus is not None:
                # Stream node-by-node so SSE subscribers see real-time progress.
                stream_input = state_input if state_input is not None else None
                last_node = ""
                async for chunk in self.graph.astream(stream_input, config, stream_mode="updates"):
                    for node_name, delta in chunk.items():
                        if node_name == "__end__":
                            continue
                        last_node = node_name
                        await emit(
                            "node_completed", node=node_name, status="ok",
                            payload={
                                "step": (delta or {}).get("step_count"),
                                "current_step": (delta or {}).get("current_step"),
                            },
                        )
                        # Emit tool events if this node executed a tool.
                        calls = (delta or {}).get("tool_calls") or []
                        results = (delta or {}).get("tool_results") or []
                        for i, c in enumerate(calls):
                            r = results[i] if i < len(results) else {}
                            await emit(
                                "tool_completed",
                                node=node_name,
                                tool=str(c.get("tool", "")),
                                status="ok" if r.get("success") else "error",
                                duration_ms=int(r.get("duration_ms") or 0),
                                payload={"tool": c.get("tool"), "arguments": c.get("arguments")},
                            )
                        verification = (delta or {}).get("verification_results") or []
                        if verification:
                            v = verification[-1]
                            await emit("verification_completed", node=node_name,
                                       status="ok" if v.get("passed") else "failed",
                                       payload={"passed": v.get("passed"),
                                                "checks": v.get("checks", [])})
                final_state = await self.graph.aget_state(config)
                result = dict(final_state.values or {})
                if tuple(final_state.next) == ("human_review",):
                    result["task_status"] = "waiting_approval"
                    if emit_terminal:
                        await emit("approval_required", node=last_node, status="pending",
                                   payload={"next_nodes": list(final_state.next)})
            else:
                if state_input is not None:
                    result = await self.graph.ainvoke(state_input, config)
                else:
                    result = await self.graph.ainvoke(None, config)
        except GraphRecursionError as exc:
            logger.warning("agent_budget_exhausted", task_id=task_id)
            snapshot = await self.graph.aget_state(config)
            result = dict(snapshot.values or {})
            result["error_info"] = f"budget exhausted: {exc}"
            result["task_status"] = "completed_with_caveats"
            if emit_terminal:
                await emit("task_budget_exceeded", status="failed", payload={"error": str(exc)})
        duration_ms = int((time.monotonic() - start) * 1000)
        final_state = await self.graph.aget_state(config)
        status = result.get("task_status", "completed")
        if tuple(final_state.next) == ("human_review",) and status == "running":
            status = "waiting_approval"
            result["task_status"] = status
        if emit_terminal and status != "waiting_approval":
            await emit(
                "task_completed" if status not in ("failed", "cancelled") else "task_failed",
                status=status, duration_ms=duration_ms,
                payload={"steps": result.get("step_count", 0), "status": status},
            )
        logger.info("agent_run_complete", task_id=task_id, steps=result.get("step_count", 0),
                    duration_ms=duration_ms, status=status)
        return {
            "task_id": task_id,
            "thread_id": thread,
            "result": result,
            "duration_ms": duration_ms,
            "mode": "mock" if self.settings.is_mock_mode else "real",
            "interrupted": bool(final_state.next),
            "next_nodes": list(final_state.next),
        }

    async def approve(self, thread_id: str, decision: str, *, task_id: str,
                      base_commit: str, patch_hash: str) -> dict[str, Any]:
        """Resume only the exact verified candidate at the human-review gate."""
        if decision not in {"approved", "rejected"}:
            raise ValueError("invalid approval decision")
        await self._ensure_ready()
        config = {"configurable": {"thread_id": thread_id},
                  "recursion_limit": self.settings.max_agent_steps * 2}
        snapshot = await self.graph.aget_state(config)
        state = snapshot.values or {}
        candidate = state.get("current_patch") or {}
        evidence = state.get("verification_results") or []
        if (state.get("task_id") != task_id or state.get("base_commit") != base_commit
                or candidate.get("patch_hash") != patch_hash or not candidate.get("unified_diff")
                or not evidence or evidence[-1].get("patch_hash") != patch_hash
                or not evidence[-1].get("passed") or not evidence[-1].get("engine_invoked")):
            raise ValueError("checkpoint candidate or verification does not match review")
        # Allow a safe retry if graph commit succeeded but the API transaction failed.
        if not snapshot.next and state.get("approval_status") == decision and state.get("final_report"):
            return dict(state)
        if tuple(snapshot.next) != ("human_review",):
            raise ValueError("task is not paused at human review")
        await self.graph.aupdate_state(config, {"approval_status": decision})
        result = await self.graph.ainvoke(None, config)
        if result.get("task_status") not in {"completed", "completed_with_caveats"}:
            raise ValueError("review did not reach a final state")
        return dict(result)

    async def asnapshot(self, thread_id: str) -> dict[str, Any] | None:
        """Async checkpoint snapshot (supports persistent saver)."""
        await self._ensure_ready()
        config = {"configurable": {"thread_id": thread_id}}
        try:
            s = await self.graph.aget_state(config)
            if not s.values:
                return None
            return {"values": s.values, "next": list(s.next)}
        except Exception:
            return None

    def snapshot(self, thread_id: str) -> dict[str, Any] | None:
        """Legacy sync snapshot. Only valid when the service is already ready
        with an in-memory saver; prefer ``await asnapshot()``."""
        if not self._ready or self.graph is None:
            return None
        config = {"configurable": {"thread_id": thread_id}}
        try:
            s = self.graph.get_state(config)
            if not s.values:
                return None
            return {"values": s.values, "next": list(s.next)}
        except Exception:
            return None
