"""Local scripted demonstration launcher. Never installs dependencies or calls models."""
from __future__ import annotations

import argparse
import importlib.metadata
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "devguard-test-runtime:0.1.0"


def command_ok(args: list[str]) -> bool:
    try:
        return subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=12, check=False).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def port_free(port: int) -> bool:
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def preflight() -> list[str]:
    issues = []
    if not ((3, 11) <= sys.version_info[:2] < (3, 13)):
        issues.append("Use Python 3.11 or 3.12.")
    for package in ("devguard-agent", "uvicorn"):
        try:
            importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            issues.append(f"Missing {package}: install backend with python -m pip install -e backend.")
    node = shutil.which("node")
    npm = shutil.which("npm")
    git = shutil.which("git")
    docker = shutil.which("docker")
    if not node or not npm:
        issues.append("Install Node.js 22 and npm.")
    elif not command_ok([node, "-e", "process.exit(+process.versions.node.split('.')[0] >= 22 ? 0 : 1)"]):
        issues.append("Use Node.js 22 or newer.")
    if not git:
        issues.append("Install Git.")
    if not (ROOT / "frontend/node_modules/vite/package.json").is_file():
        issues.append("Run npm ci in frontend.")
    if not docker or not command_ok([docker, "info"]):
        issues.append("Start Docker; target code never runs on the host.")
    elif not command_ok([docker, "image", "inspect", IMAGE]):
        issues.append(f"Build the sandbox image: docker build -f docker/Dockerfile.test -t {IMAGE} .")
    for port in (8000, 5173):
        if not port_free(port):
            issues.append(f"Local port {port} is occupied.")
    return issues


def demo_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() not in {
        "LLM_PROVIDER", "LLM_API_KEY", "LLM_BASE_URL", "EMBEDDING_ENABLED",
        "SANDBOX_ENABLED", "SANDBOX_IMAGE", "CHECKPOINT_PERSISTENT",
        "DATA_DIR", "DATABASE_URL", "CHECKPOINT_DB", "SANDBOX_NETWORK",
    }}
    env.update(LLM_PROVIDER="scripted", EMBEDDING_ENABLED="false", SANDBOX_ENABLED="true",
               SANDBOX_IMAGE=IMAGE, CHECKPOINT_PERSISTENT="true", SANDBOX_NETWORK="none",
               DATA_DIR=str(ROOT / "backend/data/demo"),
               DATABASE_URL="sqlite+aiosqlite:///./data/demo/devguard.db",
               CHECKPOINT_DB=str(ROOT / "backend/data/demo/checkpoints.sqlite"))
    return env


def wait_ready(processes: list[subprocess.Popen], timeout: float = 45) -> None:
    until = time.monotonic() + timeout
    # Do not route localhost health checks through an environment proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while time.monotonic() < until:
        if any(p.poll() is not None for p in processes):
            raise RuntimeError("A demo service exited before readiness.")
        try:
            for url in ("http://127.0.0.1:8000/api/v1/health", "http://127.0.0.1:5173/"):
                with opener.open(url, timeout=2) as response:
                    if response.status != 200:
                        raise OSError("Service not ready")
            return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError("Demo startup timed out.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check prerequisites only.")
    args = parser.parse_args()
    issues = preflight()
    if issues:
        for issue in issues:
            print("BLOCKED:", issue, file=sys.stderr)
        return 1
    print("Demo prerequisites satisfied. Scripted mode; no model API calls.")
    if args.check:
        return 0
    env = demo_env()
    (ROOT / "backend/data/demo").mkdir(parents=True, exist_ok=True)
    processes: list[subprocess.Popen] = []
    try:
        processes.append(subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
            cwd=ROOT / "backend", env=env))
        # Invoke Vite directly so no npm shell wrapper or background child is left running.
        processes.append(subprocess.Popen(
            [shutil.which("node") or "node", str(ROOT / "frontend/node_modules/vite/bin/vite.js"),
             "--host", "127.0.0.1", "--port", "5173", "--strictPort"],
            cwd=ROOT / "frontend", env=env))
        wait_ready(processes)
        print("Open http://127.0.0.1:5173 — import repair demo. Ctrl+C to stop.")
        while all(p.poll() is None for p in processes):
            time.sleep(0.5)
        return 1
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
