"""Tests proving verify_patch node truly invokes the repair engine (audit #5/#6).

Real Docker-backed end-to-end verification is exercised by the CLI/integration
run; these unit tests pin the node's wiring and its strict safety gates.
"""

from __future__ import annotations

import asyncio

from app.agent.nodes.execution_nodes import make_verify_patch
from app.core.config import Settings


def _settings():
    return Settings(data_dir="/tmp/dg_verify_unit", sandbox_enabled=False)


def test_empty_diff_never_invokes_engine():
    """Mock/scripted mode: no diff => strict failure, engine not invoked."""
    node = make_verify_patch(_settings(), engine=object(), verifier=object())
    state = {
        "current_patch": {"unified_diff": ""},
        "repo_path": "/does/not/matter",
        "task_id": "t-empty",
        "step_count": 3,
        "verification_results": [],
    }
    out = asyncio.run(node(state))
    vr = out["verification_results"][-1]
    assert vr["passed"] is False
    assert vr["engine_invoked"] is False
    assert out["step_count"] == 4


def test_no_baseline_never_invokes_engine():
    """Without baseline evidence the verifier must not be called."""
    node = make_verify_patch(_settings(), engine=object(), verifier=object())
    state = {
        "current_patch": {"unified_diff": "--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-a\n+b\n"},
        "repo_path": "/does/not/matter",
        "task_id": "t-nobase",
        "baseline_tests": {},
        "verification_results": [],
    }
    out = asyncio.run(node(state))
    vr = out["verification_results"][-1]
    assert vr["passed"] is False
    assert vr["engine_invoked"] is False


def test_real_diff_invokes_engine_and_writes_evidence(tmp_path):
    """A real diff + baseline => verifier.verify is called and its evidence
    is written back into AgentState for conditional routing."""
    src = tmp_path / "repo"
    src.mkdir()
    (src / "mod.py").write_text("def f():\n    return 1\n")
    (src / "test_mod.py").write_text("def test_f():\n    assert f() == 1\n")

    captured = {}

    class FakeVerifier:
        def verify(self, workspace, diff, baseline, snapshot):
            captured["diff"] = diff
            captured["snapshot"] = snapshot
            captured["baseline"] = baseline

            class R:
                passed = True
                fixed_failures = ["test_f"]
                new_failures = []

                def to_dict(self):
                    return {
                        "passed": True,
                        "checks": [{"name": "no_new_failures", "passed": True}],
                        "fixed_failures": ["test_f"],
                        "new_failures": [],
                        "note": "ok",
                    }

            return R()

    class FakeEngine:
        def create_workspace(self, source, task_id):
            return source

    node = make_verify_patch(_settings(), FakeEngine(), FakeVerifier())
    diff = "--- a/mod.py\n+++ b/mod.py\n@@ -1,2 +1,2 @@\n def f():\n-    return 1\n+    return 2\n"
    baseline = {
        "has_tests": True,
        "exit_code": 1,
        "collected": 1,
        "passed": 0,
        "failed": 1,
        "skipped": 0,
        "errors": 0,
        "failed_ids": ["test_mod::test_f"],
        "passed_ids": [],
        "cases": [],
    }
    state = {
        "current_patch": {"unified_diff": diff},
        "repo_path": str(src),
        "task_id": "t-wired",
        "baseline_tests": baseline,
        "verification_results": [],
    }
    out = asyncio.run(node(state))
    vr = out["verification_results"][-1]
    assert vr["passed"] is True
    assert vr["engine_invoked"] is True
    assert captured["diff"] == diff
    assert "mod.py" in captured["snapshot"]
    assert captured["baseline"].failed_ids == ["test_mod::test_f"]
