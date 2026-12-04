"""Benchmark data models.

Evaluation tasks keep the ground truth (gold patch, hidden tests, real defect
location) in a separate evaluator-only manifest that is NEVER placed in the
target repository the Agent sees. This is runtime isolation; it does not claim
the public examples are absent from any model's training data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class VisibleTask:
    """What a baseline / Agent is allowed to see."""

    task_id: str
    repository_id: str
    base_commit: str
    bug_type: str
    difficulty: str
    issue_description: str
    allowed_files: list[str]
    visible_tests: list[str] = field(default_factory=list)


@dataclass
class EvalManifest:
    """Evaluator-only ground truth. Never exposed to the Agent."""

    task_id: str
    # Gold patch is used only for dataset validation, never given to a method.
    gold_patch: str
    # Real defect location(s) as file paths (+ optional symbol), for Top-K/MRR.
    defect_locations: list[str]
    # Hidden tests copied into the workspace by the evaluator after the method
    # finishes; the method cannot read them.
    hidden_tests: dict[str, str] = field(default_factory=dict)  # filename -> source
    environment: str = "python3.11+pytest"
    dataset_version: str = "dev-v1"


@dataclass
class MethodResult:
    task_id: str
    method: str
    # Ranked candidate locations (file paths) for localization metrics.
    candidate_locations: list[str] = field(default_factory=list)
    # Candidate unified diff (may be empty).
    patch: str = ""
    tool_calls: int = 0
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    duration_ms: int = 0
    patch_attempts: int = 0
    error: str | None = None


@dataclass
class EvalVerdict:
    task_id: str
    method: str
    # repair status: independently_verified | verified_on_available_tests |
    # verification_failed | insufficient_evidence
    repair_status: str
    hidden_tests_total: int = 0
    hidden_tests_passed: int = 0
    regression_failed: bool = False
    top1_correct: bool = False
    top3_correct: bool = False
    top5_correct: bool = False
    reciprocal_rank: float = 0.0
    detail: dict[str, Any] = field(default_factory=dict)
