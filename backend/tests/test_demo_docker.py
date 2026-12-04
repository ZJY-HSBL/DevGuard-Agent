"""Opt-in integration test. Runs target code ONLY in Docker, never the host."""
import os
from pathlib import Path

import pytest

from app.agent.service import AgentService
from app.core.config import Settings
from app.providers.demo_fixture import DEMO_GOAL


@pytest.mark.asyncio
@pytest.mark.skipif(os.getenv("DEVGUARD_RUN_DOCKER_DEMO") != "1", reason="requires prepared Docker image")
async def test_scripted_fixture_repair_and_review_after_restart(tmp_path):
    source = Path(__file__).resolve().parents[2] / "examples/buggy_projects/calculator_repair"
    settings = Settings(data_dir=tmp_path, llm_provider="scripted", checkpoint_persistent=True)
    svc = AgentService(settings)
    try:
        out = await svc.run("demo-test", str(source), "demo-base", DEMO_GOAL, thread_id="demo-thread")
        state = out["result"]
        assert state["baseline_tests"]["failed"] == 1
        assert state["current_patch"]["source"] == "scripted_fixture"
        assert state["verification_results"][-1]["after"]["passed"] == 4
        assert state["verification_results"][-1]["passed"] is True
        assert out["next_nodes"] == ["human_review"]
        assert state["task_status"] == "waiting_approval"
        patch_hash = state["current_patch"]["patch_hash"]
    finally:
        await svc.aclose()
    # New service instance uses persistent checkpoint from the first service.
    restored = AgentService(settings)
    try:
        with pytest.raises(ValueError):
            await restored.approve("demo-thread", "approved", task_id="demo-test",
                                   base_commit="demo-base", patch_hash="wrong")
        approved = await restored.approve("demo-thread", "approved", task_id="demo-test",
                                           base_commit="demo-base", patch_hash=patch_hash)
        assert approved["task_status"] == "completed"
        assert approved["approval_status"] == "approved"
        assert "if not values:" not in (source / "calculator.py").read_text()
    finally:
        await restored.aclose()
