"""Failure fingerprinting and duplicate-failure suppression.

Core algorithm 2 (feedback-driven dynamic repair): classify failures, build a
fingerprint, detect repeated failures, and force a strategy switch instead of
meaningless retries.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.core.security import content_hash

FAILURE_CATEGORIES = [
    "python_syntax_error", "argument_error", "type_error", "boundary_condition_error",
    "data_state_error", "logic_error", "dependency_missing", "environment_config_error",
    "patch_conflict", "test_timeout", "test_flaky", "new_regression", "insufficient_evidence",
]


@dataclass
class FailureFingerprint:
    fingerprint: str
    category: str
    normalized_error: str
    test_id: str
    code_location: str
    patch_hash: str
    last_action: str


def classify_failure(error_text: str) -> str:
    """Map failure text to a category (deterministic, no LLM)."""
    t = error_text.lower()
    if "syntaxerror" in t:
        return "python_syntax_error"
    if "typeerror" in t:
        return "type_error"
    if "zerodivision" in t or "indexerror" in t or "keyerror" in t:
        return "boundary_condition_error"
    if "importerror" in t or "modulenotfound" in t:
        return "dependency_missing"
    if "assertionerror" in t:
        return "logic_error"
    if "timeout" in t:
        return "test_timeout"
    if "conflict" in t or "cannot apply" in t:
        return "patch_conflict"
    if "flaky" in t:
        return "test_flaky"
    if "argument" in t:
        return "argument_error"
    return "logic_error"


def normalize_error(text: str) -> str:
    """Normalize volatile parts (line numbers, addresses, tmp paths, timings)."""
    text = re.sub(r"0x[0-9a-fA-F]+", "0xADDR", text)
    text = re.sub(r"line \d+", "line N", text, flags=re.I)
    text = re.sub(r"/tmp/\S+", "/tmp/PATH", text)
    text = re.sub(r"\d+\.\d+s", "Ts", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:500]


def build_fingerprint(
    error_text: str,
    test_id: str = "",
    code_location: str = "",
    patch_hash: str = "",
    last_action: str = "",
) -> FailureFingerprint:
    category = classify_failure(error_text)
    normalized = normalize_error(error_text)
    raw = f"{category}|{normalized}|{test_id}|{code_location}|{patch_hash}|{last_action}"
    return FailureFingerprint(
        fingerprint=content_hash(raw)[:16],
        category=category,
        normalized_error=normalized,
        test_id=test_id,
        code_location=code_location,
        patch_hash=patch_hash,
        last_action=last_action,
    )


class DuplicateFailureDetector:
    """Tracks failure fingerprints and decides when to force a strategy switch."""

    def __init__(self, threshold: int = 2):
        self.threshold = threshold
        self._counts: dict[str, int] = {}
        self._history: list[FailureFingerprint] = []

    def record(self, fp: FailureFingerprint) -> int:
        self._counts[fp.fingerprint] = self._counts.get(fp.fingerprint, 0) + 1
        self._history.append(fp)
        return self._counts[fp.fingerprint]

    def is_repetitive(self, fp: FailureFingerprint) -> bool:
        return self._counts.get(fp.fingerprint, 0) >= self.threshold

    def should_switch_strategy(self, fp: FailureFingerprint) -> bool:
        """When a repeated failure is detected, force replan / strategy switch."""
        return self.is_repetitive(fp)

    def summary(self) -> dict[str, Any]:
        return {
            "unique_failures": len(self._counts),
            "total_failures": len(self._history),
            "repeated": {k: v for k, v in self._counts.items() if v >= self.threshold},
            "categories": list({fp.category for fp in self._history}),
        }
