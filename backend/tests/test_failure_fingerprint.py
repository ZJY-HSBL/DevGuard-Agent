"""Failure fingerprint and duplicate-suppression tests."""

from app.agent.failure_fingerprint import (
    DuplicateFailureDetector, build_fingerprint, classify_failure, normalize_error,
)


def test_classify_categories():
    assert classify_failure("SyntaxError: invalid syntax") == "python_syntax_error"
    assert classify_failure("ZeroDivisionError: division by zero") == "boundary_condition_error"
    assert classify_failure("ModuleNotFoundError: No module named x") == "dependency_missing"
    assert classify_failure("AssertionError: assert 1 == 2") == "logic_error"


def test_normalize_masks_volatile_parts():
    a = normalize_error("Error at line 42 in /tmp/abc123: 0xDEADBEEF took 1.23s")
    b = normalize_error("Error at line 99 in /tmp/xyz789: 0xCAFEBABE took 4.56s")
    assert a == b


def test_fingerprint_stable_and_distinct():
    fp1 = build_fingerprint("AssertionError: assert 1 == 2", "test_x", "m.py:5", "h1", "patch")
    fp2 = build_fingerprint("AssertionError: assert 1 == 2", "test_x", "m.py:5", "h1", "patch")
    fp3 = build_fingerprint("TypeError: bad arg", "test_y", "n.py:9", "h2", "patch")
    assert fp1.fingerprint == fp2.fingerprint
    assert fp1.fingerprint != fp3.fingerprint


def test_duplicate_suppression_forces_switch():
    det = DuplicateFailureDetector(threshold=2)
    fp = build_fingerprint("ZeroDivisionError", "test_empty", "calc.py", "h1", "patch")
    assert det.record(fp) == 1
    assert det.should_switch_strategy(fp) is False
    assert det.record(fp) == 2
    assert det.should_switch_strategy(fp) is True
    s = det.summary()
    assert s["total_failures"] == 2
    assert "boundary_condition_error" in s["categories"]
