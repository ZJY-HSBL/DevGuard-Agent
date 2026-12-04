"""Shared pytest fixtures."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.db.session import create_all, dispose_engine, init_db


@pytest.fixture
def test_settings(tmp_path) -> Settings:
    s = Settings(
        environment="test",
        data_dir=tmp_path / "data",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'data' / 'test.db'}",
        llm_provider="scripted",
        sandbox_enabled=False,
    )
    s.ensure_dirs()
    return s


@pytest.fixture
async def client(test_settings):
    from app.main import app

    init_db(test_settings)
    await create_all()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    await dispose_engine()
