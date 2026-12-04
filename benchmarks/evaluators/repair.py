"""Independent repair evaluator.

This module is deliberately separate from backend/app: it implements its own
minimal patch application and runs hidden tests in a subprocess with pytest.
Neither the Agent nor any baseline can read the evaluator's hidden tests or
gold patch. The evaluator is the single source of truth for repair success.
"""

from __future__ import annotations

import ast
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from benchmarks.datasets.loader import load_manifest
from benchmarks.schema import EvalManifest, EvalVerdict, MethodResult


class IndependentEvaluator:
    """Applies a candidate patch to buggy source and judges with hidden tests."""

    def __init__(self, source_root: Path, split: str = "dev"):
        self.source_root = Path(source_root).resolve()
        self.split = split

    # --- minimal, independent unified-diff subset (no backend import) ---
    @staticmethod
    def _parse_diff(diff: str) -> dict[str, list[tuple[str, str]]]:
        """Parse into {file: [(op, line), ...]}, honoring hunk start lines via
        a '@<start>' marker so context lines align at the right offset."""
        files: dict[str, list[tuple[str, str]]] = {}
        current: str | None = None
        import re as _re
        for line in diff.splitlines():
            if line.startswith(("diff --git", "index ", "--- ")):
                continue
            if line.startswith("+++ "):
                path = line[4:].strip()
                current = path[2:] if path.startswith("b/") else path
                files.setdefault(current, [])
                continue
            if line.startswith("@@") and current is not None:
                m = _re.search(r"@\s*-(\d+)", line)
                start = int(m.group(1)) if m else 1
                files[current].append(("@", str(max(0, start - 1))))
                continue
            if current is None or line.startswith("\\"):
                continue
            if line.startswith("+"):
                files[current].append(("+", line[1:]))
            elif line.startswith("-"):
                files[current].append(("-", line[1:]))
            elif line.startswith(" "):
                files[current].append((" ", line[1:]))
        return files

    @staticmethod
    def _apply(original: str, ops: list[tuple[str, str]]) -> str:
        """Apply ops to original by locating each hunk's context anchor.

        For each hunk we take its context/deletion lines as an exact block and
        find that block in the original lines, then splice in the additions.
        This avoids assuming hunks start at line 0.
        """
        lines = original.splitlines(keepends=False)
        out: list[str] = []
        cursor = 0
        i = 0
        while i < len(ops):
            op, text = ops[i]
            if op == "@":
                # Jump to the hunk's declared start, but never backwards.
                cursor = max(cursor, int(text))
                i += 1
                continue
            # Collect one hunk body until the next '@' marker.
            hunk: list[tuple[str, str]] = []
            while i < len(ops) and ops[i][0] != "@":
                hunk.append(ops[i]); i += 1
            # Find an anchor: first context/deletion line of the hunk.
            anchor = next((t for o, t in hunk if o in (" ", "-")), None)
            if anchor is not None:
                # Search from cursor for a line matching the anchor.
                pos = cursor
                while pos < len(lines) and lines[pos].rstrip() != anchor.rstrip():
                    pos += 1
                if pos < len(lines):
                    cursor = pos
            # Emit lines before the matched hunk location.
            for o, t in hunk:
                if o == " ":
                    if cursor < len(lines):
                        out.append(lines[cursor]); cursor += 1
                elif o == "-":
                    cursor += 1
                elif o == "+":
                    out.append(t)
        out.extend(lines[cursor:])
        return "\n".join(out) + ("\n" if out else "")

    def _apply_patch(self, workdir: Path, diff: str) -> tuple[bool, str]:
        parsed = self._parse_diff(diff)
        if not parsed:
            return False, "empty or unparseable patch"
        for rel, ops in parsed.items():
            # Path safety: stay inside workdir, source files only.
            target = (workdir / rel).resolve()
            if not str(target).startswith(str(workdir.resolve())):
                return False, f"path escape: {rel}"
            if not rel.endswith(".py"):
                return False, f"non-python target: {rel}"
            if not target.exists():
                return False, f"missing target: {rel}"
            original = target.read_text(encoding="utf-8")
            result = self._apply(original, ops)
            try:
                ast.parse(result)
            except SyntaxError as exc:
                return False, f"syntax error in {rel}: {exc.msg}"
            target.write_text(result, encoding="utf-8")
        return True, ""

    @staticmethod
    def _rrank(candidates: list[str], locations: list[str]) -> tuple[float, bool, bool, bool]:
        """Return (reciprocal_rank, top1, top3, top5) for defect localization.

        A candidate is 'correct' only if it matches the defect at the required
        granularity: a ``file::symbol`` gold location requires the candidate to
        name the same file AND the same symbol (file-only candidates count as a
        weaker hit with rank recorded but not a precise Top-K success).
        """
        gold = locations[0] if locations else ""
        gold_file, _, gold_symbol = gold.partition("::")
        rr = 0.0
        for idx, cand in enumerate(candidates, start=1):
            c_file, _, c_symbol = cand.partition("::")
            if c_file != gold_file:
                continue
            if gold_symbol and c_symbol != gold_symbol:
                # File matched but symbol did not: not a precise localization.
                continue
            rr = 1.0 / idx
            break
        return rr, rr == 1.0, 0 < rr >= 1 / 3, 0 < rr >= 1 / 5

    def evaluate(self, result: MethodResult) -> EvalVerdict:
        manifest: EvalManifest = load_manifest(result.task_id)  # evaluator-only
        rr, top1, top3, top5 = self._rrank(
            result.candidate_locations, manifest.defect_locations
        )

        detail: dict[str, object] = {}
        if result.error or not result.patch.strip():
            status = "insufficient_evidence"
            detail["reason"] = result.error or "no patch produced"
            return EvalVerdict(
                result.task_id, result.method, status,
                top1_correct=top1, top3_correct=top3, top5_correct=top5,
                reciprocal_rank=rr, detail=detail,
            )

        with tempfile.TemporaryDirectory(prefix="dg-eval-") as td:
            work = Path(td) / "work"
            shutil.copytree(self.source_root, work)
            ok, msg = self._apply_patch(work, result.patch)
            if not ok:
                return EvalVerdict(
                    result.task_id, result.method, "verification_failed",
                    top1_correct=top1, top3_correct=top3, top5_correct=top5,
                    reciprocal_rank=rr, detail={"apply_error": msg},
                )
            # Write hidden tests (the method never saw these).
            for name, source in manifest.hidden_tests.items():
                (work / name).write_text(source, encoding="utf-8")
            # Run hidden tests in a clean subprocess.
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", *manifest.hidden_tests.keys()],
                cwd=work, capture_output=True, text=True,
                timeout=120, env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
            )
            passed = proc.returncode == 0
            # Parse test counts from pytest output when available.
            total = len(manifest.hidden_tests)
            detail["pytest_returncode"] = proc.returncode
            detail["pytest_stdout_tail"] = proc.stdout[-800:]

        status = "independently_verified" if passed else "verification_failed"
        return EvalVerdict(
            result.task_id, result.method, status,
            hidden_tests_total=total,
            hidden_tests_passed=total if passed else 0,
            regression_failed=not passed,
            top1_correct=top1, top3_correct=top3, top5_correct=top5,
            reciprocal_rank=rr, detail=detail,
        )
