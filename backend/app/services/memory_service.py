"""Version-scoped review memory. Stores evidence metadata, never learned repairs."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import content_hash
from app.models.entities import MemoryRecord, Patch, Task


async def remember_review(session: AsyncSession, task: Task, patch: Patch, decision: str) -> None:
    if not patch.verified or decision not in {"accept", "reject"}:
        return
    signature = content_hash(f"{task.id}:{patch.patch_hash}:{decision}")
    existing = await session.scalar(select(MemoryRecord.id).where(
        MemoryRecord.project_key == task.repository_id, MemoryRecord.signature == signature,
    ))
    if existing:
        return
    session.add(MemoryRecord(
        project_key=task.repository_id, category="accepted" if decision == "accept" else "rejected",
        signature=signature, strategy="human-reviewed candidate; no automatic reuse",
        condition_json={"task_id": task.id, "base_commit": task.base_commit,
                        "patch_hash": patch.patch_hash, "mode": task.mode,
                        "validation_scope": "available_tests"},
        verified=True,
    ))


async def review_memory(session: AsyncSession, repository_id: str, base_commit: str) -> list[dict]:
    records = await session.scalars(select(MemoryRecord).where(
        MemoryRecord.project_key == repository_id,
        MemoryRecord.condition_json["base_commit"].as_string() == base_commit,
    ).order_by(MemoryRecord.created_at.desc()).limit(100))
    return [{"id": r.id, "category": r.category, "strategy": r.strategy,
             "conditions": r.condition_json, "verified": r.verified}
            for r in records.all()]
