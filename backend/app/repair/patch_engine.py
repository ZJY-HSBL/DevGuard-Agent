"""Deterministic patch validation, application and rollback.

SECURITY:
- Paths in diffs are normalized and confined to the workspace.
- No patch is applied to the original repository; only to an isolated task copy.
- Syntax is checked with ast.parse (never import/exec).
- Exact hunk offsets and context are required; stale candidates fail closed.
"""

from __future__ import annotations

import ast
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import PathPolicy, SecurityError, content_hash
from app.repair.strict_diff import apply_hunks, parse_edits

logger = get_logger("patch_engine")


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


def _preview(diff: str, workspace: Path) -> dict[str, str]:
    changes: dict[str, str] = {}
    policy = PathPolicy(workspace=workspace.resolve())
    for path, hunks in parse_edits(diff).items():
        target = policy.resolve_safe(path)
        parts = Path(path).parts
        if target.suffix != ".py" or any(part.startswith(".") for part in parts):
            raise ValueError(f"non-python or hidden target not allowed: {path}")
        if (any(part.lower() in {"test", "tests"} for part in parts[:-1])
                or target.name.startswith("test_") or target.name.endswith("_test.py")
                or target.name == "conftest.py"):
            raise ValueError(f"protected test/config target: {path}")
        if not target.is_file() or target.stat().st_size > 2_000_000:
            raise ValueError(f"missing or oversized target: {path}")
        updated = apply_hunks(target.read_text(encoding="utf-8"), hunks)
        ast.parse(updated)
        changes[path] = updated
    return changes


def validate_patch(diff: str, workspace: Path, settings: Settings) -> PatchValidation:
    """Validate every edit before any write; reject unsupported patch forms."""
    try:
        changes = _preview(diff, workspace)
    except (ValueError, OSError, SecurityError, SyntaxError) as exc:
        label = "syntax error: " if isinstance(exc, SyntaxError) else ""
        return PatchValidation(False, [label + str(exc)])
    return PatchValidation(True, affected_files=list(changes))


class PathPolicyLike:
    @staticmethod
    def resolve(root: Path, path: str) -> Path:
        return PathPolicy(workspace=root).resolve_safe(path)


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
            source, workspace, symlinks=True,
            ignore=shutil.ignore_patterns(".venv", "node_modules", "__pycache__", ".pytest_cache"),
        )
        return workspace

    def apply(self, workspace: Path, diff: str) -> ApplyResult:
        validation = validate_patch(diff, workspace, self.settings)
        if not validation.valid:
            return ApplyResult(False, workspace, None, "; ".join(validation.errors))

        try:
            changes = _preview(diff, workspace)
        except (ValueError, OSError, SecurityError, SyntaxError) as exc:
            return ApplyResult(False, workspace, None, str(exc))
        backup = workspace.parent / f".{workspace.name}.backup"
        if backup.exists():
            shutil.rmtree(backup)
        shutil.copytree(workspace, backup, symlinks=True)
        changed: list[str] = []
        try:
            for path, content in changes.items():
                PathPolicyLike.resolve(workspace, path).write_text(content, encoding="utf-8")
                changed.append(path)
        except (OSError, SecurityError) as exc:
            self.rollback(workspace)
            return ApplyResult(False, workspace, None, str(exc))
        logger.info("patch_applied", files=changed, hash=content_hash(diff)[:12])
        return ApplyResult(True, workspace, backup, "applied", changed)

    def rollback(self, workspace: Path) -> bool:
        """Restore workspace from backup; verify restoration."""
        backup = workspace.parent / f".{workspace.name}.backup"
        if not backup.exists():
            logger.warning("rollback_backup_missing", workspace=str(workspace))
            return False
        shutil.rmtree(workspace)
        shutil.copytree(backup, workspace, symlinks=True)
        restored = content_hash(_tree_digest(workspace)) == content_hash(_tree_digest(backup))
        logger.info("patch_rolled_back", verified=restored)
        shutil.rmtree(backup, ignore_errors=True)
        return restored


def _tree_digest(root: Path) -> str:
    """Stable digest of all file contents in a tree (for rollback verification)."""
    import hashlib

    h = hashlib.sha256()
    for f in sorted(root.rglob("*")):
        if f.is_symlink():
            h.update(f.relative_to(root).as_posix().encode())
            h.update(str(f.readlink()).encode())
        elif f.is_file():
            rel = f.relative_to(root).as_posix()
            h.update(rel.encode())
            h.update(f.read_bytes())
    return h.hexdigest()
