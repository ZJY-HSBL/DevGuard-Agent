"""Common API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    version: str
    mode: str  # mock | real (legacy)
    provider_mode: str = "mock"  # mock | remote_llm | local_llm
    docker_available: bool
    database_ok: bool


class RepositoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    source_type: str = Field(pattern="^(local|github)$")
    source_uri: str = Field(min_length=1)
    commit: str | None = None


class RepositoryOut(BaseModel):
    id: str
    name: str
    source_type: str
    source_uri: str
    default_commit: str | None
    indexed: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TaskCreate(BaseModel):
    repository_id: str
    goal: str = Field(min_length=1)
    commit: str | None = None


class TaskOut(BaseModel):
    id: str
    repository_id: str
    thread_id: str
    status: str
    mode: str
    current_step: str | None
    step_count: int
    user_goal: str
    created_at: datetime

    model_config = {"from_attributes": True}


class TestRunOut(BaseModel):
    id: str
    phase: str
    exit_code: int | None
    collected: int
    passed: int
    failed: int
    skipped: int
    duration_ms: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class PatchOut(BaseModel):
    id: str
    base_commit: str
    patch_hash: str
    status: str
    verified: bool
    unified_diff: str
    rationale: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class EventOut(BaseModel):
    event_id: str
    timestamp: datetime
    graph_node: str | None
    action_type: str
    tool_name: str | None
    duration_ms: int | None
    status: str
    payload: dict[str, Any]

    model_config = {"from_attributes": True}
