"""AST-aware semantic chunking.

Chunks follow function/class/module boundaries instead of raw character splits,
preserving symbol semantics. Each chunk records real path, symbol, line range,
content hash and commit — never fabricated.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

from app.core.security import content_hash
from app.core.config import Settings


@dataclass
class CodeChunk:
    project_id: str
    commit_sha: str
    file_path: str
    symbol: str | None
    start_line: int
    end_line: int
    content_hash: str
    chunk_type: str  # function | class | module | doc
    raw_content: str
    indexed_at: str | None = None


def chunk_python_file(
    source: str,
    file_path: str,
    project_id: str,
    commit_sha: str,
    max_lines: int = 120,
) -> list[CodeChunk]:
    """Split a Python file into symbol-level chunks via AST."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    lines = source.splitlines()
    chunks: list[CodeChunk] = []

    def add_chunk(node, chunk_type: str, symbol: str | None):
        start = getattr(node, "lineno", 1)
        end = getattr(node, "end_lineno", start)
        # Cap very large functions into overlapping windows to bound context.
        cursor = start
        while cursor <= end:
            window_end = min(end, cursor + max_lines - 1)
            text = "\n".join(lines[cursor - 1:window_end])
            if text.strip():
                chunks.append(CodeChunk(
                    project_id=project_id,
                    commit_sha=commit_sha,
                    file_path=file_path,
                    symbol=symbol,
                    start_line=cursor,
                    end_line=window_end,
                    content_hash=content_hash(text),
                    chunk_type=chunk_type,
                    raw_content=text,
                ))
            cursor = window_end + 1

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            add_chunk(node, "function", node.name)
        elif isinstance(node, ast.ClassDef):
            add_chunk(node, "class", node.name)
            # Methods as separate finer-grained chunks.
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    add_chunk(child, "function", f"{node.name}.{child.name}")
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        else:
            # Module-level code grouped as one chunk.
            add_chunk(node, "module", None)
    return chunks


def chunk_project(
    root: str | Path,
    project_id: str,
    commit_sha: str,
    settings: Settings,
) -> list[CodeChunk]:
    root_path = Path(root).resolve()
    skip = {".git", ".venv", "__pycache__", "node_modules", ".pytest_cache"}
    all_chunks: list[CodeChunk] = []
    for f in sorted(root_path.rglob("*.py")):
        if any(p in skip for p in f.relative_to(root_path).parts):
            continue
        if f.stat().st_size > 2_000_000:
            continue
        source = f.read_text(encoding="utf-8", errors="replace")
        rel = f.relative_to(root_path).as_posix()
        all_chunks.extend(chunk_python_file(source, rel, project_id, commit_sha))
    return all_chunks
