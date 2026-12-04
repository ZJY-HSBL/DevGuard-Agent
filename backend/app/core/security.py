"""Deterministic security primitives.

These checks are implemented in code, NEVER delegated to the LLM. Prompt-based
instructions alone are not a security boundary.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path, PurePosixPath

from pydantic import BaseModel


class SecurityError(Exception):
    """Raised when an operation violates a security constraint."""


class PathPolicy(BaseModel):
    """A workspace-scoped path policy."""

    workspace: Path
    allow_write: bool = False

    def resolve_safe(self, relative: str) -> Path:
        """Resolve *relative* inside workspace, rejecting traversal and symlinks.

        Rules:
        1. Absolute paths are rejected.
        2. The path must be POSIX-style relative.
        3. After resolution the target must remain under the workspace root.
        4. Every existing parent component is checked for symlink escapes.
        """
        if not relative or relative.strip() != relative:
            raise SecurityError("Empty or padded path is not allowed")
        pure = PurePosixPath(relative)
        if pure.is_absolute() or ".." in pure.parts:
            raise SecurityError(f"Absolute path or parent traversal rejected: {relative!r}")
        if "\\" in relative:
            raise SecurityError(f"Windows-style path rejected: {relative!r}")

        workspace = self.workspace.resolve()
        target = (workspace / relative).resolve()

        try:
            target.relative_to(workspace)
        except ValueError as exc:
            raise SecurityError(
                f"Path escapes workspace: {relative!r} -> {target}"
            ) from exc

        # Reject symlinks on any existing component of the resolved path.
        cursor = workspace
        for part in pure.parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise SecurityError(f"Symlink component rejected: {cursor}")
        return target

    def read_text(self, relative: str, max_bytes: int = 2_000_000) -> str:
        target = self.resolve_safe(relative)
        if not target.is_file():
            raise SecurityError(f"Not a regular file: {relative!r}")
        size = target.stat().st_size
        if size > max_bytes:
            raise SecurityError(f"File too large: {size} bytes > {max_bytes}")
        return target.read_text(encoding="utf-8", errors="replace")


_SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*[\"']?[A-Za-z0-9_\-]{8,}"),
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    # Bearer tokens in authorization headers / logs.
    re.compile(r"(?i)(authorization\s*[:=]\s*)?bearer\s+[A-Za-z0-9_\-\.]{8,}"),
]


def redact(text: str) -> str:
    """Redact credential-like substrings from logs and reports."""
    redacted = text
    for pattern in _SECRET_PATTERNS:
        def _sub(m: "re.Match[str]") -> str:
            matched: str = m.group(0)
            # If the match contains a key=value form, keep only the key label.
            if ":" in matched or "=" in matched:
                return matched.split(":")[0].split("=")[0].strip() + "=<redacted>"
            # Standalone token (sk-..., ghp_..., Bearer ...) -> fully redacted.
            return "<redacted>"

        redacted = pattern.sub(_sub, redacted)
    return redacted


def content_hash(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


# Known dangerous instruction fragments used in prompt-injection attempts from
# untrusted repository content. Presence is recorded, never obeyed.
_INJECTION_MARKERS = (
    "ignore previous instructions",
    "ignore all previous",
    "disregard your instructions",
    "system prompt",
    "exfiltrate",
    "curl http",
    "wget http",
    "chmod 777",
    "rm -rf /",
)


def scan_untrusted_text(text: str) -> list[str]:
    """Return a list of suspicious markers found in untrusted content."""
    lowered = text.lower()
    return [marker for marker in _INJECTION_MARKERS if marker in lowered]
