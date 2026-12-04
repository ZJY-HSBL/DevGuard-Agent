"""Built-in tool implementations — all backed by real operations.

No tool fabricates results. Every result references real files, AST output,
command output or test records.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.analysis.ast_parser import analyze_project, parse_source
from app.core.config import Settings
from app.core.security import PathPolicy, content_hash
from app.tools.registry import ToolPermission, ToolSpec, ToolRegistry
from app.tools.schemas import (
    AnalyzeFailureInput,
    InspectSymbolsInput,
    ListTreeInput,
    ReadFileInput,
    RetrieveContextInput,
    RunTestsInput,
    SearchCodeInput,
)


def _policy(repo_path: str) -> PathPolicy:
    return PathPolicy(workspace=Path(repo_path).resolve())


def build_registry(settings: Settings, test_runner=None, retrieval_service=None) -> ToolRegistry:
    registry = ToolRegistry()

    # --- list_repository_tree ---
    def list_tree(inp: ListTreeInput) -> dict[str, Any]:
        structure = analyze_project(inp.repo_path)
        files = [
            {
                "path": f.path,
                "symbols": len(f.symbols),
                "is_test": f.is_test,
                "loc": f.loc,
            }
            for f in structure.python_files
        ]
        return {"files": files, "summary": structure.summary()}

    registry.register(
        ToolSpec(
            name="list_repository_tree",
            description="List Python files and symbol counts in the target repository",
            input_schema=ListTreeInput,
            output_schema=dict,
            permission=ToolPermission.READ,
            timeout_seconds=30,
            has_side_effect=False,
            requires_approval=False,
        ),
        list_tree,
    )

    # --- read_source_file ---
    def read_file(inp: ReadFileInput) -> dict[str, Any]:
        policy = _policy(inp.repo_path)
        text = policy.read_text(inp.relative_path)
        return {
            "path": inp.relative_path,
            "content": text[:100_000],
            "sha256": content_hash(text),
            "artifact_ref": f"file://{inp.relative_path}#{content_hash(text)[:8]}",
        }

    registry.register(
        ToolSpec(
            name="read_source_file",
            description="Read a source file safely within the workspace (path-traversal protected)",
            input_schema=ReadFileInput,
            output_schema=dict,
            permission=ToolPermission.READ,
            timeout_seconds=15,
            has_side_effect=False,
            requires_approval=False,
        ),
        read_file,
    )

    # --- inspect_file_symbols ---
    def inspect_symbols(inp: InspectSymbolsInput) -> dict[str, Any]:
        policy = _policy(inp.repo_path)
        text = policy.read_text(inp.relative_path)
        fs = parse_source(inp.relative_path, text)
        return {
            "path": inp.relative_path,
            "symbols": [
                {
                    "name": s.name, "kind": s.kind,
                    "start_line": s.start_line, "end_line": s.end_line,
                    "signature": s.signature, "docstring": s.docstring,
                }
                for s in fs.symbols
            ],
        }

    registry.register(
        ToolSpec(
            name="inspect_file_symbols",
            description="Extract AST symbols (functions/classes/methods) from a file with real line numbers",
            input_schema=InspectSymbolsInput,
            output_schema=dict,
            permission=ToolPermission.READ,
            timeout_seconds=20,
            has_side_effect=False,
            requires_approval=False,
        ),
        inspect_symbols,
    )

    # --- search_code (keyword, lexical — real grep over source) ---
    def search_code(inp: SearchCodeInput) -> dict[str, Any]:
        root = Path(inp.repo_path).resolve()
        needle = inp.query.lower()
        hits: list[dict[str, Any]] = []
        skip = {".git", ".venv", "__pycache__", "node_modules"}
        for f in sorted(root.rglob("*.py")):
            if any(p in skip for p in f.relative_to(root).parts):
                continue
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
            for i, line in enumerate(lines, 1):
                if needle in line.lower():
                    hits.append({
                        "path": f.relative_to(root).as_posix(),
                        "line": i,
                        "text": line.strip()[:200],
                    })
                    if len(hits) >= inp.top_k * 5:
                        break
            if len(hits) >= inp.top_k * 5:
                break
        hits = hits[: inp.top_k]
        return {"query": inp.query, "hits": hits, "mode": "keyword"}

    registry.register(
        ToolSpec(
            name="search_code",
            description="Keyword search over Python source with real file paths and line numbers",
            input_schema=SearchCodeInput,
            output_schema=dict,
            permission=ToolPermission.READ,
            timeout_seconds=20,
            has_side_effect=False,
            requires_approval=False,
        ),
        search_code,
    )

    # --- run_baseline_tests ---
    def run_tests(inp: RunTestsInput) -> dict[str, Any]:
        if test_runner is None:
            return {"error": "test runner unavailable", "has_tests": False}
        result, norm = test_runner.run(Path(inp.repo_path), inp.pytest_args)
        return {
            "exit_code": result.exit_code,
            "timed_out": result.timed_out,
            "collected": norm.collected,
            "passed": norm.passed,
            "failed": norm.failed,
            "errors": norm.errors,
            "skipped": norm.skipped,
            "has_tests": norm.has_tests,
            "passed_ids": norm.passed_ids,
            "failed_ids": norm.failed_ids,
            "cases": norm.cases,
            "phase": inp.phase,
        }

    registry.register(
        ToolSpec(
            name="run_baseline_tests",
            description="Run baseline pytest suite inside Docker sandbox; returns real structured results",
            input_schema=RunTestsInput,
            output_schema=dict,
            permission=ToolPermission.EXECUTE,
            timeout_seconds=settings.tool_timeout_seconds,
            has_side_effect=False,
            requires_approval=False,
        ),
        run_tests,
    )

    # --- analyze_test_failure (deterministic classification) ---
    def analyze_failure(inp: AnalyzeFailureInput) -> dict[str, Any]:
        signatures = inp.failure_signatures
        classifications: list[dict[str, Any]] = []
        for sig in signatures:
            lower = sig.lower()
            category = "logic_error"
            if "zerodivision" in lower:
                category = "boundary_condition_error"
            elif "syntaxerror" in lower:
                category = "python_syntax_error"
            elif "typeerror" in lower:
                category = "type_error"
            elif "importerror" in lower or "modulenotfound" in lower:
                category = "dependency_missing"
            elif "indexerror" in lower:
                category = "boundary_condition_error"
            elif "assertionerror" in lower:
                category = "logic_error"
            elif "timeout" in lower:
                category = "test_timeout"
            classifications.append({"signature": sig[:200], "category": category})
        return {"classifications": classifications[: inp.max_results]}

    registry.register(
        ToolSpec(
            name="analyze_test_failure",
            description="Deterministically classify test failure signatures into error categories",
            input_schema=AnalyzeFailureInput,
            output_schema=dict,
            permission=ToolPermission.AUDIT,
            timeout_seconds=10,
            has_side_effect=False,
            requires_approval=False,
        ),
        analyze_failure,
    )

    # --- retrieve_code_chunks (hybrid BM25 + FAISS + RRF) ---
    def retrieve_code(inp: RetrieveContextInput) -> dict[str, Any]:
        if retrieval_service is None:
            return {"error": "retrieval service unavailable", "hits": []}
        hits = retrieval_service.search(inp.repo_path, inp.commit, inp.query, inp.top_k)
        return {
            "hits": [h.to_dict() for h in hits],
            "mode": retrieval_service.mode(inp.repo_path, inp.commit),
            "query": inp.query,
        }

    registry.register(
        ToolSpec(
            name="retrieve_code_chunks",
            description="Hybrid code retrieval (BM25+FAISS+RRF) with real file paths, symbols and line numbers",
            input_schema=RetrieveContextInput,
            output_schema=dict,
            permission=ToolPermission.READ,
            timeout_seconds=30,
            has_side_effect=False,
            requires_approval=False,
        ),
        retrieve_code,
    )

    return registry
