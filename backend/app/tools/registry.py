"""Tool Registry with structured validation and metadata.

Every registered tool declares permissions, preconditions, timeout, side-effect
flag, approval requirement and cost accounting. Tools have REAL implementations;
the registry never fabricates results.
"""

from __future__ import annotations

import inspect
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ValidationError


class ToolPermission:
    READ = "read"
    WRITE = "write"
    EXECUTE = "execute"
    AUDIT = "audit"


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: type[BaseModel]
    output_schema: type | None
    permission: str
    timeout_seconds: int
    has_side_effect: bool
    requires_approval: bool
    enabled: bool = True
    preconditions: list[str] = field(default_factory=list)
    call_count: int = 0
    total_duration_ms: float = 0.0
    failure_count: int = 0


@dataclass
class ToolResult:
    tool_name: str
    success: bool
    data: dict[str, Any]
    error: str | None = None
    duration_ms: float = 0.0
    artifact_ref: str | None = None


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, tuple[ToolSpec, Callable]] = {}

    def register(self, spec: ToolSpec, fn: Callable) -> None:
        if spec.name in self._tools:
            raise ValueError(f"Tool already registered: {spec.name}")
        self._tools[spec.name] = (spec, fn)

    def get(self, name: str) -> ToolSpec | None:
        entry = self._tools.get(name)
        return entry[0] if entry else None

    def list_specs(self) -> list[dict[str, Any]]:
        return [
            {
                "name": s.name,
                "description": s.description,
                "permission": s.permission,
                "has_side_effect": s.has_side_effect,
                "requires_approval": s.requires_approval,
                "enabled": s.enabled,
                "timeout_seconds": s.timeout_seconds,
                "call_count": s.call_count,
                "failure_count": s.failure_count,
            }
            for s, _ in self._tools.values()
        ]

    def candidates_for(self, permission_max: str = ToolPermission.EXECUTE) -> list[str]:
        """Filter tools by permission ceiling (LLM only chooses within this set)."""
        order = {
            ToolPermission.READ: 0,
            ToolPermission.AUDIT: 0,
            ToolPermission.WRITE: 1,
            ToolPermission.EXECUTE: 2,
        }
        ceiling = order.get(permission_max, 2)
        return [
            s.name for s, _ in self._tools.values()
            if s.enabled and order.get(s.permission, 2) <= ceiling
        ]

    async def execute(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        entry = self._tools.get(name)
        if entry is None:
            return ToolResult(name, False, {}, error=f"Unknown tool: {name}")
        spec, fn = entry
        if not spec.enabled:
            return ToolResult(name, False, {}, error=f"Tool disabled: {name}")
        try:
            validated = spec.input_schema(**arguments)
        except ValidationError as exc:
            spec.failure_count += 1
            return ToolResult(name, False, {}, error=f"Invalid arguments: {exc}")
        start = time.monotonic()
        try:
            if inspect.iscoroutinefunction(fn):
                data = await fn(validated)
            else:
                data = fn(validated)
            duration = (time.monotonic() - start) * 1000
            spec.call_count += 1
            spec.total_duration_ms += duration
            if not isinstance(data, dict):
                data = {"value": data}
            return ToolResult(name, True, data, duration_ms=duration,
                              artifact_ref=data.get("artifact_ref"))
        except Exception as exc:
            duration = (time.monotonic() - start) * 1000
            spec.call_count += 1
            spec.failure_count += 1
            spec.total_duration_ms += duration
            return ToolResult(name, False, {}, error=f"{type(exc).__name__}: {exc}",
                              duration_ms=duration)
