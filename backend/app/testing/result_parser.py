"""Convert sandbox output into normalized test-run data."""

from __future__ import annotations

from dataclasses import dataclass

from app.sandbox.docker_runner import SandboxResult


@dataclass
class NormalizedTests:
    collected: int
    passed: int
    failed: int
    skipped: int
    errors: int
    has_tests: bool
    passed_ids: list[str]
    failed_ids: list[str]
    cases: list[dict]


def normalize(result: SandboxResult) -> NormalizedTests:
    """Normalize a sandbox result.

    CRITICAL: if no tests were collected, has_tests=False and nothing is treated
    as "success" — an empty test suite is never a passing suite.
    """
    summary = result.summary
    collected = int(summary.get("collected", 0))
    cases = [
        {
            "nodeid": c.get("nodeid", ""),
            "outcome": c.get("outcome", "error"),
            "message": c.get("message"),
            "traceback_text": c.get("traceback"),
            "duration_ms": c.get("duration_ms"),
        }
        for c in result.tests
    ]
    passed_ids = [c["nodeid"] for c in cases if c["outcome"] == "passed"]
    failed_ids = [
        c["nodeid"] for c in cases
        if c["outcome"] in ("failed", "error")
    ]
    return NormalizedTests(
        collected=collected,
        passed=int(summary.get("passed", len(passed_ids))),
        failed=int(summary.get("failed", 0)),
        skipped=int(summary.get("skipped", 0)),
        errors=int(summary.get("errors", 0)),
        has_tests=collected > 0,
        passed_ids=passed_ids,
        failed_ids=failed_ids,
        cases=cases,
    )
