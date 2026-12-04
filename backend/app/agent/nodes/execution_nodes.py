"""Execution, observation, localization, repair, verification and report nodes."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from app.agent.state import AgentState
from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import content_hash
from app.providers.base import LLMProvider
from app.repair.patch_engine import PatchEngine
from app.repair.verifier import PatchVerifier
from app.testing.result_parser import NormalizedTests
from app.tools.registry import ToolRegistry

logger = get_logger("nodes.execution")


def make_execute_tool(registry: ToolRegistry, repo_path_getter):
    async def execute_tool(state: AgentState) -> dict[str, Any]:
        action = state.get("pending_action") or {}
        tool_name = action.get("tool_name", "")
        args = dict(action.get("arguments") or {})
        repo_path = repo_path_getter(state)
        # Inject repo_path for tools that need it, from trusted state only.
        spec = registry.get(tool_name)
        if spec is None:
            result = {"success": False, "tool_name": tool_name, "data": {}, "error": "unknown tool"}
        else:
            from app.tools.schemas import (
                InspectSymbolsInput, ListTreeInput, ReadFileInput,
                RetrieveContextInput, RunTestsInput, SearchCodeInput,
            )
            needs_repo = spec.input_schema in (
                ListTreeInput, ReadFileInput, SearchCodeInput, InspectSymbolsInput,
                RunTestsInput, RetrieveContextInput,
            )
            if needs_repo:
                args["repo_path"] = repo_path
            raw = await registry.execute(tool_name, args)
            result = {
                "success": raw.success,
                "tool_name": tool_name,
                "data": raw.data,
                "error": raw.error,
                "duration_ms": raw.duration_ms,
                "artifact_ref": raw.artifact_ref,
            }
        # Capture specific evidence into state.
        extra: dict[str, Any] = {}
        if result["success"] and tool_name == "run_baseline_tests":
            extra["baseline_tests"] = result["data"]
        if result["success"] and tool_name == "analyze_test_failure":
            extra["failure_signatures"] = [
                c["signature"] for c in result["data"].get("classifications", [])
            ]
        if result["success"] and tool_name == "search_code":
            hits = result["data"].get("hits", [])
            code_context = [
                {"type": "code_hit", "path": h.get("path"), "line": h.get("line"), "text": h.get("text")}
                for h in hits
            ]
            extra["retrieved_context"] = (state.get("retrieved_context") or []) + code_context
        if result["success"] and tool_name == "retrieve_code_chunks":
            hits = result["data"].get("hits", [])
            code_context = [
                {"type": "code_hit", "path": h.get("file_path"), "line": h.get("start_line"),
                 "text": h.get("text", "")[:80], "symbol": h.get("symbol")}
                for h in hits
            ]
            extra["retrieved_context"] = (state.get("retrieved_context") or []) + code_context
        return {
            "tool_calls": [{"tool": tool_name, "arguments": args}],
            "tool_results": [result],
            "step_count": state.get("step_count", 0) + 1,
            "current_step": "execute_tool",
            **extra,
        }

    return execute_tool


def observe_result(state: AgentState) -> dict[str, Any]:
    results = state.get("tool_results") or []
    latest = results[-1] if results else {}
    return {
        "step_count": state.get("step_count", 0) + 1,
        "current_step": "observe_result",
        "_last_observation": {
            "tool": latest.get("tool_name"),
            "success": latest.get("success"),
        },
    }


def localize_fault(state: AgentState) -> dict[str, Any]:
    """Evidence-driven deterministic fault candidate scoring.

    S(c) = w1*E + w2*R + w3*T + w4*D + w5*A
    Here we implement the available evidence subset: exception(E), retrieval(R),
    failure-test(T), static(A). Weights are fixed from the design (not tuned on test set).
    """
    weights = {"E": 0.35, "R": 0.25, "T": 0.25, "A": 0.15}
    baseline = state.get("baseline_tests") or {}
    failed_ids = baseline.get("failed_ids") or []
    context = state.get("retrieved_context") or []
    symbols_by_file: dict[str, list[str]] = {}
    for c in context:
        if c.get("type") == "code_hit" and c.get("path"):
            symbols_by_file.setdefault(c["path"], []).append(str(c.get("text", ""))[:60])

    candidates: list[dict[str, Any]] = []
    for path, hits in symbols_by_file.items():
        # E: exception-stack association approximated by failed test naming overlap.
        e_score = 0.0
        for fid in failed_ids:
            if path.replace("/", "_").replace(".py", "") in fid.lower():
                e_score = 1.0
        r_score = min(1.0, len(hits) / 5.0)  # retrieval frequency
        t_score = 1.0 if failed_ids else 0.0  # failure-test association
        a_score = 0.0  # static-analysis evidence (Phase 3+ populates)
        score = weights["E"] * e_score + weights["R"] * r_score + weights["T"] * t_score + weights["A"] * a_score
        candidates.append({
            "file_path": path,
            "symbol": None,
            "start_line": None,
            "end_line": None,
            "defect_type": "unknown",
            "evidence": {"E": e_score, "R": r_score, "T": t_score, "A": a_score},
            "score": round(score, 4),
            "uncertainty": round(1.0 - score, 4),
        })

    candidates.sort(key=lambda c: c["score"], reverse=True)
    logger.info("fault_localized", candidates=len(candidates))
    return {
        "candidate_locations": candidates[:8],
        "step_count": state.get("step_count", 0) + 1,
        "current_step": "localize_fault",
    }


def generate_test(state: AgentState) -> dict[str, Any]:
    """Record a test-generation intent with real failed-test context.

    Actual test file synthesis/writing is delivered with the repair engine in
    Phase 4. Here we attach the real failed node ids as generation targets so no
    evidence is fabricated.
    """
    baseline = state.get("baseline_tests") or {}
    targets = baseline.get("failed_ids") or []
    generated = [
        {
            "target": t,
            "status": "planned",
            "note": "test synthesis delivered in Phase 4 repair engine",
        }
        for t in targets
    ]
    return {
        "generated_tests": (state.get("generated_tests") or []) + generated,
        "step_count": state.get("step_count", 0) + 1,
        "current_step": "generate_test",
    }


def make_generate_patch(provider: LLMProvider):
    async def generate_patch(state: AgentState) -> dict[str, Any]:
        from app.agent.prompts import PATCH_GENERATION_PROMPT

        locations = state.get("candidate_locations") or []
        top = locations[0] if locations else {}
        from app.providers.demo_fixture import demo_patch

        fixture = (demo_patch(state.get("user_goal", ""), Path(state.get("repo_path", "")),
                              state.get("baseline_tests") or {})
                   if state.get("mode") == "mock" else None)
        response = None
        if fixture is not None:
            parsed = fixture
        else:
            response = await provider.generate(
                "You generate minimal unified diffs.",
                PATCH_GENERATION_PROMPT + "\nCANDIDATE: " + json.dumps(top, ensure_ascii=False),
            )
            parsed = response.parsed or {}
        diff = parsed.get("unified_diff", "") if isinstance(parsed, dict) else ""
        patch = {
            "unified_diff": diff,
            "rationale": parsed.get("rationale", "") if isinstance(parsed, dict) else "",
            "target_files": parsed.get("target_files", []) if isinstance(parsed, dict) else [],
            "patch_hash": content_hash(diff)[:16],
            "source": "scripted_fixture" if fixture is not None else (
                "mock" if state.get("mode") == "mock" else "llm"),
        }
        return {
            "current_patch": patch,
            "patch_history": [patch],
            "token_usage": state.get("token_usage", 0) + (response.total_tokens if response else 0),
            "step_count": state.get("step_count", 0) + 1,
            "current_step": "generate_patch",
        }

    return generate_patch


def _baseline_from_dict(data: dict | None) -> NormalizedTests | None:
    """Rebuild a NormalizedTests from the serialized baseline stored in state."""
    if (not data or not data.get("has_tests") or data.get("timed_out")
            or data.get("exit_code") not in (0, 1)):
        return None
    return NormalizedTests(
        collected=int(data.get("collected", 0)),
        passed=int(data.get("passed", 0)),
        failed=int(data.get("failed", 0)),
        skipped=int(data.get("skipped", 0)),
        errors=int(data.get("errors", 0)),
        has_tests=bool(data.get("has_tests")),
        passed_ids=list(data.get("passed_ids") or []),
        failed_ids=list(data.get("failed_ids") or []),
        cases=list(data.get("cases") or []),
    )


def make_verify_patch(
    settings: Settings,
    engine: PatchEngine,
    verifier: PatchVerifier,
):
    """Create the verify_patch node WITH the real repair engine wired in.

    This closes the audit gap #5/#6: a candidate unified diff is validated,
    applied to an isolated workspace, retested against the baseline, checked for
    regressions and rolled back on failure — all by the deterministic verifier.
    The resulting evidence is written back into AgentState so conditional routing
    (route_after_verify) can accept, roll back or replan based on REAL results.
    """

    async def verify_patch(state: AgentState) -> dict[str, Any]:
        patch = state.get("current_patch") or {}
        diff = patch.get("unified_diff", "")
        repo_path = state.get("repo_path", "")
        task_id = state.get("task_id", "unknown")

        # Strict gate: a patch with no diff can never be verified (mock mode path).
        if not diff.strip():
            result = {
                "passed": False,
                "checks": [
                    {"name": "patch_nonempty", "passed": False},
                ],
                "note": "empty diff — no candidate patch to verify (scripted/mock mode)",
                "engine_invoked": False,
            }
            return {
                "verification_results": [dict(result, patch_hash=patch.get("patch_hash"))],
                "step_count": state.get("step_count", 0) + 1,
                "current_step": "verify_patch",
            }

        baseline = _baseline_from_dict(state.get("baseline_tests"))
        if baseline is None or not repo_path:
            result = {
                "passed": False,
                "checks": [{"name": "baseline_available", "passed": False}],
                "note": "no baseline test evidence or repo path — cannot verify",
                "engine_invoked": False,
            }
            return {
                "verification_results": [dict(result, patch_hash=patch.get("patch_hash"))],
                "step_count": state.get("step_count", 0) + 1,
                "current_step": "verify_patch",
            }

        # Snapshot original source so the verifier can detect test deletion /
        # assertion weakening on the patched workspace.
        src = Path(repo_path).resolve()
        snapshot = {
            f.relative_to(src).as_posix(): f.read_text(encoding="utf-8", errors="replace")
            for f in src.rglob("*.py")
            if not f.is_symlink() and ".git" not in f.relative_to(src).parts
        }

        workspace = engine.create_workspace(src, task_id)

        # PatchVerifier.verify is synchronous (Docker subprocess); run it in a
        # worker thread so the LangGraph event loop is not blocked.
        report = await asyncio.to_thread(
            verifier.verify, workspace, diff, baseline, snapshot
        )
        payload = report.to_dict()
        payload["engine_invoked"] = True
        payload["workspace"] = str(workspace)
        logger.info(
            "agent_verify_patch",
            task_id=task_id,
            passed=report.passed,
            fixed=len(report.fixed_failures),
            new=len(report.new_failures),
        )
        return {
            "verification_results": [dict(payload, patch_hash=patch.get("patch_hash"))],
            "step_count": state.get("step_count", 0) + 1,
            "current_step": "verify_patch",
        }

    return verify_patch


def make_recover(provider: LLMProvider):
    async def recover_from_failure(state: AgentState) -> dict[str, Any]:
        actions = state.get("tool_results") or []
        last = actions[-1] if actions else {}
        error = str(last.get("error", ""))[:300]
        history = [a.get("action") for a in (state.get("tool_calls") or [])][-5:]
        budget = state.get("execution_budget", {})
        decision = {
            "action": "replan_task",
            "tool_name": "",
            "arguments": {},
            "short_decision_summary": f"recover from failure: {error[:80]}",
            "recent_actions": history,
        }
        if state.get("mode") == "mock" and state.get("verification_results"):
            # The fixed fixture has no alternative learned repair strategy.
            decision["action"] = "terminate"
        elif state.get("retry_count", 0) >= 2:
            decision["action"] = "terminate"
        elif state.get("step_count", 0) >= budget.get("max_steps", 40):
            decision["action"] = "terminate"
        return {
            "pending_action": decision,
            "retry_count": state.get("retry_count", 0) + 1,
            "step_count": state.get("step_count", 0) + 1,
            "current_step": "recover_from_failure",
        }

    return recover_from_failure


def replan_task(state: AgentState) -> dict[str, Any]:
    plan = state.get("task_plan") or []
    return {
        "task_plan": plan + [{"step": len(plan) + 1, "action": "retrieve_context", "replanned": True}],
        "step_count": state.get("step_count", 0) + 1,
        "current_step": "replan_task",
    }


def human_review(state: AgentState) -> dict[str, Any]:
    """Interrupt point. Approval status is set externally by the API/CLI."""
    return {
        "task_status": "waiting_approval",
        "step_count": state.get("step_count", 0) + 1,
        "current_step": "human_review",
    }


def finalize_task(state: AgentState) -> dict[str, Any]:
    from app.agent.router import has_verified_candidate
    verified = has_verified_candidate(state)
    approved = state.get("approval_status") == "approved"
    locations = state.get("candidate_locations") or []
    report = {
        "task_id": state.get("task_id"),
        "goal": state.get("user_goal"),
        "candidate_locations": locations[:5],
        "patch_attempts": len(state.get("patch_history") or []),
        "verification_passed": verified,
        "approval": state.get("approval_status"),
        "steps": state.get("step_count", 0),
        "mode": state.get("mode"),
        "limitations": [
            "No real LLM API key configured; decisions are from a scripted provider (mock mode).",
            "Any scripted fixture patch is predefined, not generated by an LLM; no autonomous repair claim.",
        ] if state.get("mode") == "mock" else [],
    }
    status = "completed" if (verified and approved) else "completed_with_caveats"
    report["patch_source"] = (state.get("current_patch") or {}).get("source")
    return {
        "final_report": json.dumps(report, ensure_ascii=False, indent=2),
        "task_status": status,
        "step_count": state.get("step_count", 0) + 1,
        "current_step": "finalize_task",
    }
