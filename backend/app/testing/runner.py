"""High-level test execution service wrapping the sandbox."""

from __future__ import annotations

from pathlib import Path

from app.core.config import Settings
from app.core.logging import get_logger
from app.sandbox.docker_runner import DockerSandbox, SandboxResult
from app.testing.result_parser import NormalizedTests, normalize

logger = get_logger("testing")


class TestRunner:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.sandbox = DockerSandbox(settings)

    def run(
        self,
        repo_path: Path,
        pytest_args: list[str] | None = None,
        timeout_seconds: int | None = None,
    ) -> tuple[SandboxResult, NormalizedTests]:
        result = self.sandbox.run_tests(repo_path, pytest_args, timeout_seconds)
        norm = normalize(result)
        logger.info(
            "test_run_complete",
            exit_code=result.exit_code,
            collected=norm.collected,
            passed=norm.passed,
            failed=norm.failed,
            has_tests=norm.has_tests,
        )
        return result, norm
