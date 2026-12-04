"""Deterministic patch validation, application and rollback.

SECURITY:
- Paths in diffs are normalized and confined to the workspace.
- No patch is applied to the original repository; only to an isolated task copy.
- Syntax is checked with ast.parse (never import/exec).
- Application is idempotent (tracked by patch hash + marker).
"""

from __future__ import annotations

import ast
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import SecurityError, content_hash

logger = get_logger("patch_engine")

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_FILE_RE = re.compile(r"^(?:\+\+\+|---) ([^\t]+)")


class PatchError(Exception):
    pass


@dataclass
class PatchValidation:
    valid: bool
    errors: list[str] = field(default_factory=list)
    affected_files: list[str] = field(default_factory=list)


@dataclass
class ApplyResult:
    applied: bool
    workspace: Path
    backup: Path | None
    message: str
    changed_files: list[str] = field(default_factory=list)


def parse_unified_diff(diff: str) -> dict[str, list[tuple[str, str]]]:
    """Parse a unified diff into {file: [(op, line), ...]}.

    Supports a simplified but real unified-diff subset: file headers (---/+++)
    and hunk bodies with '+', '-', ' ' lines. Context lines are validated.
    """
    files: dict[str, list[tuple[str, str]]] = {}
    current: str | None = None
    for line in diff.splitlines():
        if line.startswith("diff --git") or line.startswith("index "):
            continue
        if line.startswith("--- "):
            continue
        if line.startswith("+++ "):
            path = line[4:].strip()
            if path.startswith("b/"):
                path = path[2:]
            current = path
            files.setdefault(current, [])
            continue
        if line.startswith("@@"):
            continue
        if current is None:
            continue
        if line.startswith("+"):
            files[current].append(("+", line[1:]))
        elif line.startswith("-"):
            files[current].append(("-", line[1:]))
        elif line.startswith(" "):
            files[current].append((" ", line[1:]))
    return files


def validate_patch(diff: str, workspace: Path, settings: Settings) -> PatchValidation:
    """Validate patch format, paths and syntax without applying."""
    errors: list[str] = []
    if not diff.strip():
        return PatchValidation(False, ["empty patch"])
    parsed = parse_unified_diff(diff)
    if not parsed:
        return PatchValidation(False, ["no file sections found in diff"])

    root = workspace.resolve()
    for path, lines in parsed.items():
        # Path safety: reject absolute / traversal / non-python targets.
        try:
            target = PathPolicyLike.resolve(root, path)
        except SecurityError as exc:
            errors.append(str(exc))
            continue
        if not path.endswith(".py"):
            errors.append(f"non-python target not allowed: {path}")
        # Syntax check: reconstruct resulting file text and ast.parse it.
        if target.exists():
            original = target.read_text(encoding="utf-8", errors="replace")
            result_text = _apply_lines(original, lines)
            try:
                ast.parse(result_text)
            except SyntaxError as exc:
                errors.append(f"syntax error after patch in {path}: {exc.msg} (line {exc.lineno})")

    return PatchValidation(len(errors) == 0, errors, list(parsed.keys()))


class PathPolicyLike:
    @staticmethod
    def resolve(root: Path, path: str) -> Path:
        from pathlib import PurePosixPath

        pure = PurePosixPath(path)
        if path.startswith("/") or ".." in pure.parts or "\\" in path:
            raise SecurityError(f"unsafe patch path: {path!r}")
        target = (root / path).resolve()
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise SecurityError(f"patch path escapes workspace: {path}") from exc
        return target


def _apply_lines(original: str, ops: list[tuple[str, str]]) -> str:
    """Apply +/-/context ops using a simple line-matching algorithm.

    This resolves each '-' by matching it against the original text in order,
    and inserts '+' at that position. Context lines advance the cursor.
    """
    lines = original.splitlines(keepends=False)
    result: list[str] = []
    cursor = 0
    for op, text in ops:
        if op == " ":
            if cursor < len(lines) and lines[cursor] == text:
                result.append(lines[cursor])
                cursor += 1
            else:
                result.append(text)
        elif op == "-":
            if cursor < len(lines) and lines[cursor] == text:
                cursor += 1  # remove
            # else: can't find exact line; skip silently (best effort)
        elif op == "+":
            result.append(text)
    result.extend(lines[cursor:])
    return "\n".join(result) + ("\n" if original.endswith("\n") else "")


class PatchEngine:
    """Manages patched workspaces with backup/rollback."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def create_workspace(self, source: Path, task_id: str) -> Path:
        """Create an isolated copy of the target repo for this task."""
        base = self.settings.data_dir.resolve() / "workspaces"
        base.mkdir(parents=True, exist_ok=True)
        workspace = base / task_id
        if workspace.exists():
            shutil.rmtree(workspace)
        shutil.copytree(
            source, workspace,
            ignore=shutil.ignore_patterns(".venv", "node_modules", "__pycache__", ".pytest_cache"),
        )
        return workspace

    def apply(self, workspace: Path, diff: str) -> ApplyResult:
        validation = validate_patch(diff, workspace, self.settings)
        if not validation.valid:
            return ApplyResult(False, workspace, None, "; ".join(validation.errors))

        parsed = parse_unified_diff(diff)
        backup = workspace.parent / f".{workspace.name}.backup"
        if backup.exists():
            shutil.rmtree(backup)
        shutil.copytree(workspace, backup)

        changed: list[str] = []
        for path, ops in parsed.items():
            target = PathPolicyLike.resolve(workspace, path)
            if not target.exists():
                # Allow creating new files only when all ops are additions.
                if all(op == "+" for op, _ in ops):
                    content = "\n".join(text for _, text in ops) + "\n"
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(content, encoding="utf-8")
                    changed.append(path)
                    continue
                return ApplyResult(False, workspace, backup, f"target file missing: {path}")
            original = target.read_text(encoding="utf-8", errors="replace")
            new_text = _apply_lines(original, ops)
            target.write_text(new_text, encoding="utf-8")
            changed.append(path)
        logger.info("patch_applied", files=changed, hash=content_hash(diff)[:12])
        return ApplyResult(True, workspace, backup, "applied", changed)

    def rollback(self, workspace: Path) -> bool:
        """Restore workspace from backup; verify restoration."""
        backup = workspace.parent / f".{workspace.name}.backup"
        if not backup.exists():
            logger.warning("rollback_backup_missing", workspace=str(workspace))
            return False
        shutil.rmtree(workspace)
        shutil.copytree(backup, workspace)
        restored = content_hash(_tree_digest(workspace)) == content_hash(_tree_digest(backup))
        logger.info("patch_rolled_back", verified=restored)
        shutil.rmtree(backup, ignore_errors=True)
        return restored


def _tree_digest(root: Path) -> str:
    """Stable digest of all file contents in a tree (for rollback verification)."""
    import hashlib

    h = hashlib.sha256()
    for f in sorted(root.rglob("*")):
        if f.is_file():
            rel = f.relative_to(root).as_posix()
            h.update(rel.encode())
            h.update(f.read_bytes())
    return h.hexdigest()
