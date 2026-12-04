"""Docker-isolated pytest execution.

The untrusted target repository is mounted read-only at /workspace and tests run
as a non-root user with no network, no docker socket and hard resource limits.
Results are emitted as JSON to a task-owned writable results directory.

SECURITY INVARIANTS (enforced in code, not prompts):
- network=none, no privileged mode, no docker socket mount
- read-only rootfs, non-root user (nobody)
- CPU / memory / pids / output-size limits
- no API keys or host secrets inherited into the container
- execution timeout with forced kill
- failing to start the sandbox never falls back to host execution
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger("sandbox")


class SandboxUnavailable(Exception):
    """Raised when the sandbox cannot run. Never silently degrade to host."""


@dataclass
class SandboxResult:
    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool
    tests: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)


# The runner script is copied into the container. pytest-json-report is avoided
# (extra dependency); instead we use pytest's built-in junitxml output.
_RUNNER_PY = r'''
import json, sys, subprocess, pathlib
result_dir = pathlib.Path("/results")
out = result_dir / "junit.xml"
cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml=" + str(out)] + sys.argv[1:]
try:
    proc = subprocess.run(cmd, cwd="/workspace", timeout=120, capture_output=True, text=True)
    payload = {
        "exit_code": proc.returncode,
        "stdout": proc.stdout[-200000:],
        "stderr": proc.stderr[-200000:],
        "junit_exists": out.exists(),
        "timed_out": False,
    }
except subprocess.TimeoutExpired as e:
    payload = {"exit_code": None, "stdout": "", "stderr": "TIMEOUT", "junit_exists": False, "timed_out": True,
               "timeout_stdout": (e.stdout or b"")[-50000:].decode(errors="replace")}
(result_dir / "result.json").write_text(json.dumps(payload))
'''

_JUNIT_SCRIPT = r'''
import json, pathlib, xml.etree.ElementTree as ET
p = pathlib.Path("/results/junit.xml")
out = {"tests": [], "summary": {"collected":0,"passed":0,"failed":0,"skipped":0,"errors":0,"duration":0.0}}
if not p.exists():
    print(json.dumps(out)); raise SystemExit(0)
root = ET.parse(p).getroot()
suite = root if root.tag == "testsuite" else root.find("testsuite")
if suite is not None:
    out["summary"]["collected"] = int(suite.get("tests", 0))
    out["summary"]["errors"] = int(suite.get("errors", 0))
    out["summary"]["skipped"] = int(suite.get("skipped", 0))
    try:
        out["summary"]["duration"] = float(suite.get("time", 0.0))
    except ValueError:
        pass
    for tc in suite.iter("testcase"):
        outcome = "passed"
        msg = None
        tb = None
        if tc.find("failure") is not None:
            outcome = "failed"; f = tc.find("failure"); msg = f.get("message"); tb = f.text
        elif tc.find("error") is not None:
            outcome = "error"; e = tc.find("error"); msg = e.get("message"); tb = e.text
        elif tc.find("skipped") is not None:
            outcome = "skipped"
        out["tests"].append({
            "nodeid": tc.get("classname", "") + "::" + tc.get("name", ""),
            "outcome": outcome, "message": msg, "traceback": tb,
            "duration_ms": float(tc.get("time", 0.0)) * 1000 if tc.get("time") else None,
        })
    out["summary"]["passed"] = sum(1 for t in out["tests"] if t["outcome"] == "passed")
    out["summary"]["failed"] = sum(1 for t in out["tests"] if t["outcome"] == "failed")
    out["summary"]["errors"] = sum(1 for t in out["tests"] if t["outcome"] == "error")
print(json.dumps(out))
'''


class DockerSandbox:
    def __init__(self, settings: Settings):
        self.settings = settings

    def _preflight(self) -> None:
        if not self.settings.sandbox_enabled:
            raise SandboxUnavailable("Sandbox execution is disabled by configuration")
        if shutil.which("docker") is None:
            raise SandboxUnavailable("docker binary not found")
        probe = subprocess.run(
            ["docker", "info"], capture_output=True, text=True, timeout=20
        )
        if probe.returncode != 0:
            raise SandboxUnavailable(f"Docker daemon unavailable: {probe.stderr[-300:]}")

    def run_tests(
        self,
        repo_path: Path,
        pytest_args: list[str] | None = None,
        timeout_seconds: int | None = None,
    ) -> SandboxResult:
        """Run pytest inside a hardened container; never on the host."""
        self._preflight()
        repo_path = repo_path.resolve()
        if not (repo_path / ".git").exists() and not (repo_path / "pyproject.toml").exists():
            # Not necessarily a git repo (e.g. example project); allow if it has tests.
            if not any(repo_path.rglob("test_*.py")):
                raise SandboxUnavailable(f"Not a recognisable Python project: {repo_path}")

        timeout = timeout_seconds or self.settings.tool_timeout_seconds
        # Docker bind-mount sources MUST be absolute paths.
        data_dir = self.settings.data_dir.expanduser().resolve()
        data_dir.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix="dg-sandbox-", dir=str(data_dir))).resolve()
        try:
            results_dir = tmp / "results"
            results_dir.mkdir()
            # Container runs as nobody (65534); grant write on the task-owned
            # results directory only. Workspace stays read-only.
            import os as _os

            _os.chmod(results_dir, 0o777)
            (results_dir / "runner.py").write_text(_RUNNER_PY, encoding="utf-8")
            (results_dir / "junit_parse.py").write_text(_JUNIT_SCRIPT, encoding="utf-8")
            _os.chmod(results_dir / "runner.py", 0o644)
            _os.chmod(results_dir / "junit_parse.py", 0o644)

            container_name = f"dg-test-{uuid.uuid4().hex[:12]}"
            # Deliberately minimal environment - no API keys, no proxy secrets.
            safe_env = {
                "PYTHONHASHSEED": "0",
                "PYTHONDONTWRITEBYTECODE": "1",
                "PATH": "/usr/local/bin:/usr/bin:/bin",
                "HOME": "/tmp",
            }
            cmd = [
                "docker", "run", "--rm",
                "--name", container_name,
                "--network", self.settings.sandbox_network,
                "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges",
                "--read-only",
                "--user", "65534:65534",  # nobody
                "--cpus", str(self.settings.sandbox_cpu_limit),
                "--memory", self.settings.sandbox_memory_limit,
                "--pids-limit", str(self.settings.sandbox_pids_limit),
                "--tmpfs", "/tmp:rw,size=64m,mode=1777",
                "-v", f"{repo_path}:/workspace:ro",
                "-v", f"{results_dir}:/results:rw",
                "-e", "PYTHONDONTWRITEBYTECODE=1",
            ]
            for k, v in safe_env.items():
                if k not in ("PYTHONDONTWRITEBYTECODE",):
                    cmd += ["-e", f"{k}={v}"]
            cmd += [
                self.settings.sandbox_image,
                "python", "/results/runner.py",
            ]
            if pytest_args:
                cmd += pytest_args

            timed_out = False
            try:
                proc = subprocess.run(
                    cmd, capture_output=True, text=True, timeout=timeout + 30,
                    env={k: v for k, v in os.environ.items() if not k.upper().endswith("_KEY")},
                )
                stdout, stderr, rc = proc.stdout[-200_000:], proc.stderr[-20_000:], proc.returncode
            except subprocess.TimeoutExpired:
                timed_out = True
                subprocess.run(["docker", "rm", "-f", container_name], capture_output=True, timeout=20)
                stdout, stderr, rc = "", "SANDBOX_TIMEOUT", None

            # Parse results emitted by the in-container runner.
            result_file = results_dir / "result.json"
            tests: list[dict[str, Any]] = []
            summary: dict[str, Any] = {}
            if result_file.exists():
                try:
                    payload = json.loads(result_file.read_text(encoding="utf-8"))
                    # The wrapper itself exits 0 even when pytest fails.
                    # Preserve container startup/transport errors; otherwise
                    # use the actual pytest exit status, not wrapper status.
                    if rc == 0 and not timed_out:
                        rc = payload.get("exit_code")
                    timed_out = timed_out or bool(payload.get("timed_out"))
                    stdout = payload.get("stdout", stdout)
                    stderr = payload.get("stderr", stderr) or payload.get("timeout_stdout", stderr)
                    if payload.get("junit_exists"):
                        parse = subprocess.run(
                            [
                                "docker", "run", "--rm", "--network", "none",
                                "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                                "--read-only", "--user", "65534:65534",
                                "-v", f"{results_dir}:/results:ro",
                                self.settings.sandbox_image,
                                "python", "/results/junit_parse.py",
                            ],
                            capture_output=True, text=True, timeout=60,
                        )
                        if parse.returncode == 0:
                            parsed = json.loads(parse.stdout.strip().splitlines()[-1])
                            tests = parsed.get("tests", [])
                            summary = parsed.get("summary", {})
                except (json.JSONDecodeError, OSError, subprocess.SubprocessError) as exc:
                    logger.warning("sandbox_result_parse_failed", error=str(exc))

            return SandboxResult(
                exit_code=rc, stdout=stdout, stderr=stderr,
                timed_out=timed_out, tests=tests, summary=summary,
            )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
