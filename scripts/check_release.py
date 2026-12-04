"""Validate one release manifest against source package versions, offline."""
import ast
import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def validate(root: Path = ROOT) -> str:
    manifest = json.loads((root / "release.json").read_text(encoding="utf-8"))
    version = manifest["version"]
    match = re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-(alpha|beta|rc)\.(0|[1-9]\d*))?", version)
    if not match:
        raise ValueError("Unsupported version format")
    major, minor, patch, stage, serial = match.groups()
    expected_python = f"{major}.{minor}.{patch}"
    if stage:
        expected_python += {"alpha": "a", "beta": "b", "rc": "rc"}[stage] + serial
    if manifest["channel"] != (stage or "stable") or manifest["python_version"] != expected_python:
        raise ValueError("Release channel or Python version mismatch")
    project = tomllib.loads((root / "backend/pyproject.toml").read_text(encoding="utf-8"))
    module = ast.parse((root / "backend/app/__init__.py").read_text(encoding="utf-8"))
    runtime = next(ast.literal_eval(n.value) for n in module.body if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == "__version__" for t in n.targets))
    package = json.loads((root / "frontend/package.json").read_text(encoding="utf-8"))
    lock = json.loads((root / "frontend/package-lock.json").read_text(encoding="utf-8"))
    if project["project"]["version"] != expected_python or runtime != expected_python:
        raise ValueError("Backend version mismatch")
    if any(x != version for x in (package["version"], lock["version"], lock["packages"][""]["version"])):
        raise ValueError("Frontend version mismatch")
    notes = f"docs/releases/v{version}.md"
    if manifest["notes"] != notes or not (root / notes).is_file():
        raise ValueError("Release notes missing or unexpected path")
    return version


if __name__ == "__main__":
    print(validate())
