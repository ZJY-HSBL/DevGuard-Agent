"""Test result normalization tests."""

from app.sandbox.docker_runner import SandboxResult
from app.testing.result_parser import normalize


def test_empty_suite_is_not_success():
    r = SandboxResult(exit_code=5, stdout="no tests ran", stderr="", timed_out=False, summary={"collected": 0})
    n = normalize(r)
    assert n.has_tests is False
    assert n.collected == 0


def test_normalizes_pass_fail():
    r = SandboxResult(
        exit_code=1,
        stdout="",
        stderr="",
        timed_out=False,
        summary={"collected": 2, "passed": 1, "failed": 1, "skipped": 0},
        tests=[
            {"nodeid": "a::test_ok", "outcome": "passed"},
            {"nodeid": "a::test_bad", "outcome": "failed", "message": "assert 1 == 2"},
        ],
    )
    n = normalize(r)
    assert n.has_tests is True
    assert n.passed_ids == ["a::test_ok"]
    assert n.failed_ids == ["a::test_bad"]
