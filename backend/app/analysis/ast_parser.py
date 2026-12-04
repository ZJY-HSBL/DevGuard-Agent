"""AST-based structural analysis of Python source.

SECURITY: This module parses source text with `ast.parse`. It NEVER imports,
execs or evaluates untrusted target code.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.security import content_hash


@dataclass
class SymbolInfo:
    name: str
    kind: str  # function | class | method | async_function
    start_line: int
    end_line: int
    signature: str
    docstring: str | None = None
    decorators: list[str] = field(default_factory=list)


@dataclass
class ImportInfo:
    module: str
    names: list[str]
    level: int  # relative import level, 0 for absolute
    line: int


@dataclass
class FileStructure:
    path: str
    symbols: list[SymbolInfo]
    imports: list[ImportInfo]
    is_test: bool
    content_hash: str
    loc: int


@dataclass
class ProjectStructure:
    root: str
    python_files: list[FileStructure]
    config_files: list[str]
    test_files: list[str]
    total_symbols: int

    def summary(self) -> dict[str, Any]:
        kinds: dict[str, int] = {}
        for f in self.python_files:
            for s in f.symbols:
                kinds[s.kind] = kinds.get(s.kind, 0) + 1
        return {
            "python_files": len(self.python_files),
            "test_files": len(self.test_files),
            "config_files": len(self.config_files),
            "total_symbols": self.total_symbols,
            "symbol_kinds": kinds,
        }


def _unparse(node: ast.AST | None) -> str:
    if node is None:
        return ""
    try:
        return ast.unparse(node)
    except Exception:
        return ""


def _signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = _unparse(node.args)
    returns = _unparse(node.returns)
    ret = f" -> {returns}" if returns else ""
    return f"({args}){ret}"


def parse_source(path: str, source: str) -> FileStructure:
    """Parse a single Python source string into structural information."""
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError:
        # Still record the file with no symbols; analysis continues.
        tree = ast.parse("", filename=path)

    symbols: list[SymbolInfo] = []
    imports: list[ImportInfo] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.Import):
                imports.append(
                    ImportInfo(
                        module="",
                        names=[a.name for a in node.names],
                        level=0,
                        line=node.lineno,
                    )
                )
            else:
                imports.append(
                    ImportInfo(
                        module=node.module or "",
                        names=[a.name for a in node.names],
                        level=node.level,
                        line=node.lineno,
                    )
                )

    def visit(node: ast.AST, class_name: str | None = None) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                symbols.append(
                    SymbolInfo(
                        name=child.name,
                        kind="class",
                        start_line=child.lineno,
                        end_line=getattr(child, "end_lineno", child.lineno),
                        signature=f"class {child.name}",
                        docstring=ast.get_docstring(child),
                        decorators=[_unparse(d) for d in child.decorator_list],
                    )
                )
                visit(child, class_name=child.name)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                kind = "async_function" if isinstance(child, ast.AsyncFunctionDef) else (
                    "method" if class_name else "function"
                )
                symbols.append(
                    SymbolInfo(
                        name=child.name,
                        kind=kind,
                        start_line=child.lineno,
                        end_line=getattr(child, "end_lineno", child.lineno),
                        signature=f"{'async ' if kind == 'async_function' else ''}def {child.name}{_signature(child)}",
                        docstring=ast.get_docstring(child),
                        decorators=[_unparse(d) for d in child.decorator_list],
                    )
                )
                visit(child, class_name=class_name)
            else:
                visit(child, class_name=class_name)

    visit(tree)
    symbols.sort(key=lambda s: s.start_line)
    is_test = Path(path).name.startswith("test_") or Path(path).name.endswith("_test.py")
    return FileStructure(
        path=path,
        symbols=symbols,
        imports=imports,
        is_test=is_test,
        content_hash=content_hash(source),
        loc=len(source.splitlines()),
    )


def analyze_project(root: str | Path, max_file_bytes: int = 2_000_000) -> ProjectStructure:
    """Walk a project directory and parse all Python files structurally."""
    root_path = Path(root).resolve()
    python_files: list[FileStructure] = []
    config_files: list[str] = []
    test_files: list[str] = []
    skip_dirs = {
        ".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache",
        "node_modules", "dist", "build", ".tox", ".ruff_cache",
    }

    for file_path in sorted(root_path.rglob("*")):
        if file_path.is_symlink() or not file_path.is_file():
            continue
        rel = file_path.relative_to(root_path)
        if any(part in skip_dirs for part in rel.parts):
            continue
        if file_path.suffix == ".py":
            if file_path.stat().st_size > max_file_bytes:
                continue
            source = file_path.read_text(encoding="utf-8", errors="replace")
            fs = parse_source(str(rel.as_posix()), source)
            python_files.append(fs)
            if fs.is_test:
                test_files.append(str(rel.as_posix()))
        elif file_path.name in {
            "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt",
            "pytest.ini", "tox.ini", "Dockerfile", "compose.yaml",
        }:
            config_files.append(str(rel.as_posix()))

    total_symbols = sum(len(f.symbols) for f in python_files)
    return ProjectStructure(
        root=str(root_path),
        python_files=python_files,
        config_files=config_files,
        test_files=test_files,
        total_symbols=total_symbols,
    )
