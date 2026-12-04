"""Regression-constrained patch verification.

A patch is verified ONLY by deterministic checks against real test runs —
never by LLM natural-language judgement. Implements the 10 acceptance conditions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import Settings
from app.core.logging import get_logger
from app.repair.patch_engine import PatchEngine, PatchValidation, validate_patch
from app.testing.runner import TestRunner
from app.testing.result_parser import NormalizedTests

logger = get_logger("verifier")


@dataclass
class VerificationReport:
    passed: bool
    checks: list[dict] = field(default_factory=list)
    baseline: NormalizedTests | None = None
    after: NormalizedTests | None = None
    new_failures: list[str] = field(default_factory=list)
    fixed_failures: list[str] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "checks": self.checks,
            "new_failures": self.new_failures,
            "fixed_failures": self.fixed_failures,
            "baseline": {
                "collected": self.baseline.collected, "passed": self.baseline.passed,
                "failed": self.baseline.failed,
            } if self.baseline else None,
            "after": {
                "collected": self.after.collected, "passed": self.after.passed,
                "failed": self.after.failed,
            } if self.after else None,
            "note": self.note,
        }


class PatchVerifier:
    def __init__(self, settings: Settings, runner: TestRunner, engine: PatchEngine):
        self.settings = settings
        self.runner = runner
        self.engine = engine

    def verify(
        self,
        workspace: Path,
        diff: str,
        baseline: NormalizedTests,
        original_source_snapshot: dict[str, str],
    ) -> VerificationReport:
        report = VerificationReport(passed=False)

        # 1. Patch applies (format + path + syntax validation).
        validation: PatchValidation = validate_patch(diff, workspace, self.settings)
        report.checks.append({"name": "patch_valid", "passed": validation.valid,
                              "detail": "; ".join(validation.errors)})
        if not validation.valid:
            report.note = "patch failed validation"
            return report

        # 2. Apply to isolated workspace.
        apply = self.engine.apply(workspace, diff)
        report.checks.append({"name": "patch_applies", "passed": apply.applied,
                              "detail": apply.message})
        if not apply.applied:
            report.note = "patch failed to apply"
            return report

        # 5 & 6. No test deletion / assertion weakening: compare test files.
        test_files_before = {k: v for k, v in original_source_snapshot.items() if "test" in k.lower()}
        test_files_after: dict[str, str] = {}
        for path in test_files_before:
            f = workspace / path
            if f.exists():
                test_files_after[path] = f.read_text(encoding="utf-8", errors="replace")
        no_delete = len(test_files_after) == len(test_files_before)
        report.checks.append({"name": "tests_not_deleted", "passed": no_delete})
        assert_count_before = sum(v.count("assert ") for v in test_files_before.values())
        assert_count_after = sum(v.count("assert ") for v in test_files_after.values())
        no_weaken = assert_count_after >= assert_count_before
        report.checks.append({"name": "assertions_not_weakened", "passed": no_weaken,
                              "detail": f"before={assert_count_before}, after={assert_count_after}"})

        # 3 & 4. Run tests on patched workspace, compare to baseline.
        result, after = self.runner.run(workspace)
        report.baseline = baseline
        report.after = after
        has_tests = after.has_tests
        report.checks.append({"name": "tests_collected", "passed": has_tests,
                              "detail": f"collected={after.collected}"})
        if not has_tests:
            report.note = "no tests collected; cannot verify"
            return report

        before_failed = set(baseline.failed_ids)
        after_failed = set(after.failed_ids)
        report.new_failures = sorted(after_failed - before_failed)
        report.fixed_failures = sorted(before_failed - after_failed)
        no_regression = len(report.new_failures) == 0
        report.checks.append({"name": "no_new_failures", "passed": no_regression,
                              "detail": f"new={report.new_failures}"})

        # A patch must fix at least one previously failing test OR all were passing
        # and none regressed (regression-prevention patch).
        fixes_something = len(report.fixed_failures) > 0
        all_passed_before = baseline.failed == 0 and baseline.errors == 0
        meaningful = fixes_something or all_passed_before
        report.checks.append({"name": "meaningful_change", "passed": meaningful,
                              "detail": f"fixed={report.fixed_failures}"})

        # 9. Independent verification evidence: unavailable in this phase.
        report.checks.append({
            "name": "independent_verification", "passed": False,
            "detail": "no independent hidden test set available (see docs/EVALUATION.md)",
        })
        report.note = ("candidate patch passes available verification; independent "
                       "verification evidence insufficient — cannot claim defect fully resolved")

        # Overall: all blocking checks pass EXCEPT independent verification,
        # which is reported separately as a limitation rather than a hard failure.
        blocking = [c for c in report.checks if c["name"] != "independent_verification"]
        report.passed = all(c["passed"] for c in blocking)
        logger.info("patch_verified", passed=report.passed,
                    new_failures=len(report.new_failures), fixed=len(report.fixed_failures))
        return report
