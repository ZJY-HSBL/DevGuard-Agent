"""UI contract tests; no real model or Docker required."""
from pathlib import Path

import pytest

from app.core.config import Settings, get_settings
from app.workspace_api import benchmark_runs, runtime_settings


@pytest.mark.asyncio
async def test_settings_does_not_expose_secret_or_url():
    settings = Settings(llm_provider="openai_compatible", llm_api_key="test-secret-key",
                        llm_base_url="https://example.invalid/v1")
    data = await runtime_settings(settings)
    assert data["configured"] is True
    assert "api_key" not in data and "llm_base_url" not in data
    assert "test-secret-key" not in str(data)


@pytest.mark.asyncio
async def test_saved_benchmarks_remain_explicitly_stub():
    runs = await benchmark_runs()
    assert all("stub" in r["mode"] for r in runs)


@pytest.mark.asyncio
async def test_source_reader_scoped_to_demo(client, test_settings):
    from app.main import app

    app.dependency_overrides[get_settings] = lambda: test_settings
    try:
        imported = await client.post("/api/v1/repositories/demo")
        assert imported.status_code == 200
        repo_id = imported.json()["id"]
        res = await client.get(f"/api/v1/repositories/{repo_id}/file", params={"path": "calculator.py"})
        assert res.status_code == 200
        assert "def average" in res.json()["content"]
        for path in ("../../etc/passwd", ".git/config", str(Path("/etc/passwd"))):
            res = await client.get(f"/api/v1/repositories/{repo_id}/file", params={"path": path})
            assert res.status_code == 400
    finally:
        app.dependency_overrides.pop(get_settings, None)


@pytest.mark.asyncio
async def test_benchmark_catalog_has_no_hidden_answers():
    from app.workspace_api import benchmark_catalog
    catalog = await benchmark_catalog()
    assert len(catalog["methods"]) == 5
    assert catalog["real_model_enabled"] is False
    assert "gold_patch" not in str(catalog) and "hidden_tests" not in str(catalog)
