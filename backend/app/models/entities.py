"""Database entities for repositories, tasks, tests, patches and evaluations.

Design invariants enforced here or in the service layer:
- Repositories store only a key-reference to credentials, never plaintext API keys.
- Patches cannot be marked as successful unless verification passed (service layer).
- Approvals bind to a specific patch hash.
- Every task owns an isolated workspace path.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.models.base import Base, TimestampMixin, utc_now


def _uuid() -> str:
    return str(uuid.uuid4())


class Repository(TimestampMixin, Base):
    __tablename__ = "repositories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)  # local | github
    source_uri: Mapped[str] = mapped_column(Text, nullable=False)
    default_commit: Mapped[str | None] = mapped_column(String(40))
    workspace_path: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    indexed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    versions: Mapped[list["RepositoryVersion"]] = relationship(back_populates="repository")
    tasks: Mapped[list["Task"]] = relationship(back_populates="repository")


class RepositoryVersion(TimestampMixin, Base):
    __tablename__ = "repository_versions"
    __table_args__ = (
        UniqueConstraint("repository_id", "commit_sha", name="uq_repo_commit"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    repository_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    checked_out_path: Mapped[str] = mapped_column(Text, nullable=False)

    repository: Mapped[Repository] = relationship(back_populates="versions")


class Task(TimestampMixin, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_tasks_status", "status"),
        Index("ix_tasks_repo", "repository_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    repository_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    thread_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, default=_uuid)
    base_commit: Mapped[str] = mapped_column(String(40), nullable=False)
    user_goal: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="created", nullable=False)
    mode: Mapped[str] = mapped_column(String(16), default="mock", nullable=False)  # mock | real
    current_step: Mapped[str | None] = mapped_column(String(64))
    step_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    token_usage: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_info: Mapped[str | None] = mapped_column(Text)
    final_report: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    repository: Mapped[Repository] = relationship(back_populates="tasks")
    events: Mapped[list["TaskEvent"]] = relationship(back_populates="task")
    test_runs: Mapped[list["TestRun"]] = relationship(back_populates="task")
    patches: Mapped[list["Patch"]] = relationship(back_populates="task")


class TaskEvent(Base):
    __tablename__ = "task_events"
    __table_args__ = (Index("ix_events_task_time", "task_id", "timestamp"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    event_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    graph_node: Mapped[str | None] = mapped_column(String(64))
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    tool_name: Mapped[str | None] = mapped_column(String(64))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    artifact_refs: Mapped[list[str]] = mapped_column(JSON, default=list)

    task: Mapped[Task] = relationship(back_populates="events")


class AgentCheckpoint(TimestampMixin, Base):
    __tablename__ = "agent_checkpoints"
    __table_args__ = (
        UniqueConstraint("thread_id", "checkpoint_id", name="uq_thread_checkpoint"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    thread_id: Mapped[str] = mapped_column(String(64), nullable=False)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    checkpoint_id: Mapped[str] = mapped_column(String(64), nullable=False)
    state_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class ToolInvocation(TimestampMixin, Base):
    __tablename__ = "tool_invocations"
    __table_args__ = (Index("ix_tool_task", "task_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    arguments_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    result_summary: Mapped[str | None] = mapped_column(Text)
    artifact_ref: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    permission_level: Mapped[str] = mapped_column(String(16), nullable=False)
    has_side_effect: Mapped[bool] = mapped_column(Boolean, default=False)


class TestRun(TimestampMixin, Base):
    __tablename__ = "test_runs"
    __table_args__ = (Index("ix_testrun_task", "task_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    phase: Mapped[str] = mapped_column(String(24), nullable=False)  # baseline | targeted | regression
    command: Mapped[str] = mapped_column(Text, nullable=False)
    exit_code: Mapped[int | None] = mapped_column(Integer)
    collected: Mapped[int] = mapped_column(Integer, default=0)
    passed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    raw_output_ref: Mapped[str | None] = mapped_column(Text)
    coverage_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    task: Mapped[Task] = relationship(back_populates="test_runs")
    test_cases: Mapped[list["TestCase"]] = relationship(back_populates="run")


class TestCase(Base):
    __tablename__ = "test_cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("test_runs.id", ondelete="CASCADE"), nullable=False
    )
    nodeid: Mapped[str] = mapped_column(Text, nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    duration_ms: Mapped[float | None] = mapped_column(Float)
    message: Mapped[str | None] = mapped_column(Text)
    traceback_text: Mapped[str | None] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(String(16), default="original")  # original | generated | independent

    run: Mapped[TestRun] = relationship(back_populates="test_cases")


class Patch(TimestampMixin, Base):
    __tablename__ = "patches"
    __table_args__ = (Index("ix_patch_task", "task_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    base_commit: Mapped[str] = mapped_column(String(40), nullable=False)
    patch_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    unified_diff: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default="candidate", nullable=False)
    # candidate | applied | verified | rejected | rolled_back
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    task: Mapped[Task] = relationship(back_populates="patches")
    verifications: Mapped[list["PatchVerification"]] = relationship(back_populates="patch")
    approvals: Mapped[list["Approval"]] = relationship(back_populates="patch")


class PatchVerification(TimestampMixin, Base):
    __tablename__ = "patch_verifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    patch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("patches.id", ondelete="CASCADE"), nullable=False
    )
    check_name: Mapped[str] = mapped_column(String(64), nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    detail: Mapped[str | None] = mapped_column(Text)

    patch: Mapped[Patch] = relationship(back_populates="verifications")


class Approval(TimestampMixin, Base):
    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    patch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("patches.id", ondelete="CASCADE"), nullable=False
    )
    patch_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)  # accept | reject | request_changes
    reviewer: Mapped[str] = mapped_column(String(64), default="local-user")
    note: Mapped[str | None] = mapped_column(Text)

    patch: Mapped[Patch] = relationship(back_populates="approvals")


class MemoryRecord(TimestampMixin, Base):
    __tablename__ = "memory_records"
    __table_args__ = (Index("ix_memory_project", "project_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_key: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)  # success | failure
    defect_type: Mapped[str | None] = mapped_column(String(64))
    signature: Mapped[str] = mapped_column(String(64), nullable=False)
    strategy: Mapped[str | None] = mapped_column(Text)
    condition_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    effect_score: Mapped[float | None] = mapped_column(Float)


class DocumentIndex(TimestampMixin, Base):
    __tablename__ = "document_indexes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    repository_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    symbol: Mapped[str | None] = mapped_column(String(255))
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    chunk_type: Mapped[str] = mapped_column(String(32), nullable=False)
    raw_content: Mapped[str] = mapped_column(Text, nullable=False)


class BenchmarkRun(TimestampMixin, Base):
    __tablename__ = "benchmark_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    suite: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    mode: Mapped[str] = mapped_column(String(16), default="mock", nullable=False)
    finished: Mapped[bool] = mapped_column(Boolean, default=False)

    results: Mapped[list["BenchmarkResult"]] = relationship(back_populates="run")


class BenchmarkResult(TimestampMixin, Base):
    __tablename__ = "benchmark_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("benchmark_runs.id", ondelete="CASCADE"), nullable=False
    )
    instance_id: Mapped[str] = mapped_column(String(128), nullable=False)
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    patch_attempts: Mapped[int] = mapped_column(Integer, default=0)
    invalid_tool_calls: Mapped[int] = mapped_column(Integer, default=0)
    repeated_failures: Mapped[int] = mapped_column(Integer, default=0)
    token_usage: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    failure_reason: Mapped[str | None] = mapped_column(Text)

    run: Mapped[BenchmarkRun] = relationship(back_populates="results")


class ModelConfiguration(TimestampMixin, Base):
    __tablename__ = "model_configurations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    base_url: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    # Never store the key itself; only a non-reversible reference label.
    api_key_ref: Mapped[str | None] = mapped_column(String(128))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
