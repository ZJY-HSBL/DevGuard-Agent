"""Independent scoring of candidate patches, with fail-closed Docker execution.

Scoring does not consume the agent's claimed verification result. The strict
text patch parser is shared with the repair engine; hidden tests remain outside
its workspace until evaluation. Runtime isolation is not a malicious-code proof.
"""
from __future__ import annotations

import ast
import re
import shutil
import tempfile
from pathlib import Path, PurePosixPath

from app.repair.strict_diff import apply_hunks, parse_edits
from benchmarks.datasets.loader import load_manifest, load_visible_tasks
from benchmarks.schema import EvalVerdict, MethodResult


class IndependentEvaluator:
    def __init__(self, source_root: Path, split: str = "dev"):
        self.source_root = Path(source_root).resolve()
        self.split = split

    @staticmethod
    def _apply_patch(workdir: Path, diff: str, allowed_files: list[str]) -> tuple[bool, str]:
        """Validate all edits before writing any, including test protection."""
        try:
            changes = {}
            for rel, hunks in parse_edits(diff).items():
                path = PurePosixPath(rel)
                if (rel not in allowed_files or path.is_absolute() or ".." in path.parts
                        or "\\" in rel or any(part.startswith(".") for part in path.parts)
                        or path.suffix != ".py" or path.name.startswith("test_")
                        or path.name.endswith("_test.py") or path.name == "conftest.py"
                        or any(part.lower() in {"test", "tests"} for part in path.parts[:-1])):
                    raise ValueError(f"protected or out-of-scope target: {rel}")
                target = workdir.joinpath(*path.parts)
                for parent in [target, *target.parents]:
                    if parent == workdir:
                        break
                    if parent.is_symlink():
                        raise ValueError(f"symlink target: {rel}")
                target.resolve().relative_to(workdir.resolve())
                if not target.is_file() or target.stat().st_size > 2_000_000:
                    raise ValueError(f"missing or oversized target: {rel}")
                result = apply_hunks(target.read_text(encoding="utf-8"), hunks)
                ast.parse(result)
                changes[target] = result
            for target, result in changes.items():
                target.write_text(result, encoding="utf-8")
            return True, ""
        except (OSError, ValueError, SyntaxError) as exc:
            return False, f"patch rejected: {exc}"

    @staticmethod
    def _rrank(candidates: list[str], locations: list[str]) -> tuple[float, bool, bool, bool]:
        gold = set(locations)
        for idx, candidate in enumerate(candidates, start=1):
            if candidate in gold or candidate.partition("::")[0] in gold:
                return 1.0 / idx, idx == 1, idx <= 3, idx <= 5
        return 0.0, False, False, False

    def evaluate(self, result: MethodResult) -> EvalVerdict:
        manifest = load_manifest(result.task_id)
        task = next((t for t in load_visible_tasks(self.split) if t.task_id == result.task_id), None)
        if task is None:
            raise ValueError("Task does not belong to this evaluation split")
        rr, top1, top3, top5 = self._rrank(result.candidate_locations, manifest.defect_locations)

        def verdict(status: str, detail: dict, *, total: int = 0, passed: int = 0,
                    regression_failed: bool = False) -> EvalVerdict:
            return EvalVerdict(result.task_id, result.method, status,
                               hidden_tests_total=total, hidden_tests_passed=passed,
                               regression_failed=regression_failed, top1_correct=top1,
                               top3_correct=top3, top5_correct=top5,
                               reciprocal_rank=rr, detail=detail)

        if result.error or not result.patch.strip():
            return verdict("insufficient_evidence", {"reason": result.error or "no patch produced"})
        with tempfile.TemporaryDirectory(prefix="dg-eval-") as td:
            work = Path(td) / "work"
            shutil.copytree(self.source_root, work, symlinks=True,
                            ignore=shutil.ignore_patterns(".git", ".env*", "__pycache__", ".venv"))
            ok, msg = self._apply_patch(work, result.patch, task.allowed_files)
            if not ok:
                return verdict("verification_failed", {"apply_error": msg})
            if not manifest.hidden_tests:
                return verdict("insufficient_evidence", {"reason": "no independent tests"})
            for name, source in manifest.hidden_tests.items():
                if not re.fullmatch(r"test_hidden_[A-Za-z0-9_]+\.py", name) or (work / name).exists() or (work / name).is_symlink():
                    return verdict("verification_failed", {"reason": "unsafe hidden test path"})
                (work / name).write_text(source, encoding="utf-8")
            # Lazy import keeps structural dataset checks model/daemon independent.
            from app.core.config import Settings
            from app.sandbox.docker_runner import SandboxUnavailable
            from app.testing.runner import TestRunner
            try:
                runner = TestRunner(Settings(data_dir=Path(td) / "sandbox"))
                raw, hidden = runner.run(work, list(manifest.hidden_tests))
                regression_raw, regression = runner.run(work)
            except (SandboxUnavailable, OSError, TimeoutError) as exc:
                return verdict("insufficient_evidence", {"reason": f"sandbox unavailable: {exc}"})
            hidden_passed = (raw.exit_code == 0 and not raw.timed_out and hidden.collected > 0
                             and hidden.passed == hidden.collected)
            regression_passed = (regression_raw.exit_code == 0 and not regression_raw.timed_out
                                 and regression.collected > 0 and regression.passed == regression.collected)
            detail = {"execution": "docker", "hidden_exit_code": raw.exit_code,
                      "regression_exit_code": regression_raw.exit_code,
                      "regression_collected": regression.collected}
            return verdict("independently_verified" if hidden_passed and regression_passed
                           else "verification_failed", detail, total=hidden.collected,
                           passed=hidden.passed, regression_failed=not regression_passed)
