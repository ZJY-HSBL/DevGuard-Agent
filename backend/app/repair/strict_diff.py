"""Small, strict text-diff subset for existing UTF-8 Python files.

No fuzzy application, renames, binary patches or file creation/deletion. A
mismatch rejects the entire candidate before any file is written.
"""
from __future__ import annotations

import re

_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?$")


def parse_edits(diff: str) -> dict[str, list[tuple[int, int, int, int, list[str]]]]:
    if not diff.strip() or len(diff.encode()) > 200_000:
        raise ValueError("empty or oversized patch")
    rows = diff.splitlines()
    files: dict[str, list[tuple[int, int, int, int, list[str]]]] = {}
    i = 0
    while i < len(rows):
        if rows[i].startswith(("diff --git ", "index ")):
            i += 1
            continue
        if not rows[i].startswith("--- a/") or i + 1 >= len(rows):
            raise ValueError("expected old file header")
        path = rows[i][6:]
        if rows[i + 1] != f"+++ b/{path}" or path in files:
            raise ValueError("mismatched or duplicate file header")
        i += 2
        hunks: list[tuple[int, int, int, int, list[str]]] = []
        while i < len(rows) and rows[i].startswith("@@"):
            m = _HUNK.fullmatch(rows[i])
            if m is None:
                raise ValueError("invalid hunk header")
            old, old_count, new, new_count = (int(m[1]), int(m[2] or 1), int(m[3]), int(m[4] or 1))
            i += 1
            body: list[str] = []
            consumed_old = consumed_new = 0
            while consumed_old < old_count or consumed_new < new_count:
                if i >= len(rows) or not rows[i] or rows[i][0] not in " +-":
                    raise ValueError("invalid or truncated hunk")
                line = rows[i]
                body.append(line)
                consumed_old += line[0] != "+"
                consumed_new += line[0] != "-"
                if consumed_old > old_count or consumed_new > new_count:
                    raise ValueError("hunk line count mismatch")
                i += 1
            if not any(line[0] in "+-" for line in body):
                raise ValueError("hunk contains no changes")
            hunks.append((old, old_count, new, new_count, body))
        if not hunks:
            raise ValueError("file section without hunks")
        files[path] = hunks
    if not files:
        raise ValueError("no file sections")
    return files


def apply_hunks(original: str, hunks: list[tuple[int, int, int, int, list[str]]]) -> str:
    if original and not original.endswith("\n"):
        raise ValueError("source without final newline is unsupported")
    lines = original.splitlines()
    result: list[str] = []
    cursor = 0
    for old, old_count, new, new_count, body in hunks:
        start = old if old_count == 0 else old - 1
        output_start = new if new_count == 0 else new - 1
        if start < cursor or start > len(lines):
            raise ValueError("overlapping or out-of-range hunk")
        result.extend(lines[cursor:start])
        if len(result) != output_start:
            raise ValueError("new hunk offset mismatch")
        cursor = start
        for line in body:
            op, value = line[0], line[1:]
            if op in " -":
                if cursor >= len(lines) or lines[cursor] != value:
                    raise ValueError("source context mismatch; stale patch")
                cursor += 1
            if op in " +":
                result.append(value)
    result.extend(lines[cursor:])
    return "\n".join(result) + ("\n" if result else "")
