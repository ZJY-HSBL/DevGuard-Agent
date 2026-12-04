"""Repository importer with pinned commits and safety constraints.

SECURITY RULES:
- Only local paths and public https GitHub URLs are accepted.
- No git hooks, no submodules, no arbitrary scripts are executed.
- Repository size and import time are bounded.
- Imported code is never imported/executed in the controller process.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings
from app.core.security import content_hash

_GITHUB_RE = re.compile(
    r"^https://github\.com/(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)
_COMMIT_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")


class ImportError_(Exception):
    pass


@dataclass
class ImportResult:
    workspace_path: Path
    commit_sha: str
    source_type: str
    source_uri: str
    file_count: int
    total_bytes: int


def resolve_commit(repo_dir: Path, commit: str | None) -> str:
    """Resolve and pin a commit; default to current HEAD."""
    ref = commit or "HEAD"
    try:
        out = subprocess.run(
            ["git", "rev-parse", ref],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        raise ImportError_(f"Failed to resolve commit {ref!r}: {exc}") from exc
    sha = out.stdout.strip()
    if not _COMMIT_RE.fullmatch(sha):
        raise ImportError_(f"Invalid commit SHA resolved: {sha!r}")
    return sha


def _count_files(path: Path) -> tuple[int, int]:
    count = 0
    total = 0
    skip = {".git", ".venv", "node_modules", "__pycache__"}
    for f in path.rglob("*"):
        if not f.is_symlink() and f.is_file() and not any(p in skip for p in f.relative_to(path).parts):
            count += 1
            total += f.stat().st_size
    return count, total


def import_local_repository(
    source_path: str | Path, settings: Settings, commit: str | None = None
) -> ImportResult:
    """Copy a local git repository into an isolated task workspace."""
    src = Path(source_path).expanduser().resolve()
    if not src.is_dir():
        raise ImportError_(f"Local source is not a directory: {src}")

    settings.ensure_dirs()
    key = content_hash(str(src))[:12] + "-" + uuid.uuid4().hex[:12]
    workspace = settings.data_dir / "repositories" / key
    if workspace.exists():
        shutil.rmtree(workspace)
    workspace.parent.mkdir(parents=True, exist_ok=True)

    file_count, total_bytes = _count_files(src)
    if total_bytes > 100 * 1024 * 1024:
        raise ImportError_(f"Repository too large: {total_bytes} bytes (limit 100MB)")

    shutil.copytree(src, workspace, symlinks=True,
                    ignore=shutil.ignore_patterns(".venv", "node_modules", "__pycache__", ".git"))

    # If the source has no git history (e.g. bundled example projects), create a
    # throwaway git repo in the isolated workspace so the version can still be
    # pinned by a deterministic commit hash.
    if not (workspace / ".git").exists():
        try:
            subprocess.run(["git", "init", "-q"], cwd=workspace, check=True, timeout=30,
                           capture_output=True)
            subprocess.run(["git", "add", "-A"], cwd=workspace, check=True, timeout=30,
                           capture_output=True)
            env = {**dict(__import__("os").environ), "GIT_AUTHOR_NAME": "DevGuard",
                   "GIT_AUTHOR_EMAIL": "devguard@local", "GIT_COMMITTER_NAME": "DevGuard",
                   "GIT_COMMITTER_EMAIL": "devguard@local"}
            subprocess.run(["git", "commit", "-qm", "imported snapshot"], cwd=workspace,
                           check=True, timeout=30, capture_output=True, env=env)
        except (subprocess.SubprocessError, OSError) as exc:
            raise ImportError_(f"Failed to pin local snapshot: {exc}") from exc
    sha = resolve_commit(workspace, commit)
    # Force checkout of the pinned commit and disable hooks/submodules.
    env = {"GIT_CONFIG_NOSYSTEM": "1", "HUSKY": "0"}
    subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "checkout", "--force", sha],
        cwd=workspace, env={**dict(__import__("os").environ), **env},
        capture_output=True, text=True, timeout=60, check=True,
    )
    fc, tb = _count_files(workspace)
    return ImportResult(workspace, sha, "local", str(src), fc, tb)


def parse_github_url(url: str) -> tuple[str, str]:
    match = _GITHUB_RE.fullmatch(url.strip())
    if not match:
        raise ImportError_(
            "Only public https://github.com/<owner>/<repo> URLs are supported"
        )
    return match.group("owner"), match.group("repo")


def import_github_repository(
    url: str, settings: Settings, commit: str | None = None, max_bytes: int = 100 * 1024 * 1024
) -> ImportResult:
    """Clone public GitHub repo into isolated workspace, pinned to a commit.

    SECURITY: --no-recurse-submodules and hooks disabled; no scripts executed.
    """
    owner, repo = parse_github_url(url)
    settings.ensure_dirs()
    key = content_hash(f"github:{owner}/{repo}:{commit or 'HEAD'}")[:12] + "-" + uuid.uuid4().hex[:12]
    workspace = settings.data_dir / "repositories" / key
    if workspace.exists():
        shutil.rmtree(workspace)
    workspace.parent.mkdir(parents=True, exist_ok=True)

    clone_url = f"https://github.com/{owner}/{repo}.git"
    try:
        subprocess.run(
            [
                "git", "-c", "core.hooksPath=/dev/null",
                "clone", "--no-recurse-submodules", "--depth", "50",
                clone_url, str(workspace),
            ],
            capture_output=True, text=True, timeout=180, check=True,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        raise ImportError_(f"GitHub clone failed: {exc}") from exc

    file_count, total_bytes = _count_files(workspace)
    if total_bytes > max_bytes:
        shutil.rmtree(workspace, ignore_errors=True)
        raise ImportError_(f"Repository too large: {total_bytes} bytes (limit {max_bytes})")

    sha = resolve_commit(workspace, commit)
    subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "checkout", "--force", sha],
        cwd=workspace, capture_output=True, text=True, timeout=60, check=True,
    )
    return ImportResult(workspace, sha, "github", clone_url, file_count, total_bytes)
