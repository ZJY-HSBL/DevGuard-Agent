import pytest

from app.db.session import create_all, dispose_engine, get_session_factory, init_db
from app.models.entities import Patch, Task
from app.services.memory_service import remember_review, review_memory


@pytest.mark.asyncio
async def test_review_memory_scoped_and_idempotent(test_settings):
    init_db(test_settings)
    await create_all()
    try:
        async with get_session_factory()() as session:
            task = Task(id="task", repository_id="repo", thread_id="thread", base_commit="abc",
                        user_goal="fix", mode="mock", status="waiting_approval")
            patch = Patch(id="patch", task_id="task", base_commit="abc", patch_hash="hash",
                          unified_diff="demo", verified=True, status="verified")
            await remember_review(session, task, patch, "accept")
            await session.flush()
            await remember_review(session, task, patch, "accept")
            await session.commit()
            rows = await review_memory(session, "repo", "abc")
            assert len(rows) == 1 and rows[0]["conditions"]["mode"] == "mock"
            assert await review_memory(session, "repo", "other") == []
            assert await review_memory(session, "other", "abc") == []
    finally:
        await dispose_engine()
