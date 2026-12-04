"""Baseline interface.

All methods share the same visible-only input and the same independent
evaluator. Baselines may NOT access EvalManifest (gold patch / hidden tests).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from benchmarks.schema import MethodResult, VisibleTask


class Baseline(ABC):
    name: str = "base"
    description: str = ""

    @abstractmethod
    def solve(self, task: VisibleTask, source_root: Path) -> MethodResult:
        """Produce ranked candidate locations + a candidate patch, from visible
        inputs only. Must not read evaluator manifests."""
        ...
