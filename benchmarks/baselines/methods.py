"""Five comparison methods (instruction 34) + Ours.

All are rule-based stubs sharing the same visible task and evaluator. See
strategies.py for the mock-mode caveat.
"""

from __future__ import annotations

from pathlib import Path

from benchmarks.baselines.base import Baseline
from benchmarks.baselines.strategies import make_result
from benchmarks.schema import MethodResult, VisibleTask


class DirectLLM(Baseline):
    """B1: description + code context -> patch, no tool loop, no localization."""

    name = "direct_llm"
    description = "single-shot patch, no tools"

    def solve(self, task: VisibleTask, source_root: Path) -> MethodResult:
        return make_result(task, self.name, source_root,
                           use_patch=True, use_retrieval=False,
                           use_evidence=False, tool_calls=0)


class StandardReAct(Baseline):
    """B2: decision/tool/observation loop, no DevGuard ranking or recovery."""

    name = "react"
    description = "standard ReAct, naive retrieval, no evidence ranking"

    def solve(self, task: VisibleTask, source_root: Path) -> MethodResult:
        return make_result(task, self.name, source_root,
                           use_patch=True, use_retrieval=True,
                           use_evidence=False, tool_calls=3)


class PlanExecute(Baseline):
    """B3: plan then execute fixed steps."""

    name = "plan_execute"
    description = "plan-and-execute with fixed steps"

    def solve(self, task: VisibleTask, source_root: Path) -> MethodResult:
        return make_result(task, self.name, source_root,
                           use_patch=True, use_retrieval=True,
                           use_evidence=False, tool_calls=4)


class ReActRAG(Baseline):
    """B4: ReAct + code retrieval, without evidence ranking / recovery."""

    name = "react_rag"
    description = "ReAct + code RAG (keyword retrieval)"

    def solve(self, task: VisibleTask, source_root: Path) -> MethodResult:
        return make_result(task, self.name, source_root,
                           use_patch=True, use_retrieval=True,
                           use_evidence=False, tool_calls=5)


class DevGuardAgent(Baseline):
    """Ours: evidence-driven localization + hybrid retrieval (stubs) + patch."""

    name = "ours"
    description = "DevGuard-Agent (evidence-driven location, recovery stub)"

    def solve(self, task: VisibleTask, source_root: Path) -> MethodResult:
        return make_result(task, self.name, source_root,
                           use_patch=True, use_retrieval=True,
                           use_evidence=True, tool_calls=6)


ALL_METHODS: list[type[Baseline]] = [
    DirectLLM, StandardReAct, PlanExecute, ReActRAG, DevGuardAgent,
]


def build_method(name: str) -> Baseline:
    for cls in ALL_METHODS:
        inst = cls()
        if inst.name == name:
            return inst
    raise ValueError(f"unknown method: {name}")
