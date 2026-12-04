"""DevGuard CLI — shares the same core services as the Web API.

No duplicated repair logic: every command calls app.services.* exactly like the
REST API does.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
from pathlib import Path

import click

from app import __version__
from app.core.config import get_settings
from app.db.session import create_all, get_session_factory, init_db
from app.repositories.importer import ImportError_
from app.services.repository_service import RepositoryService

# benchmarks/ lives at the repository root (three levels above this file).
# Added after imports to keep the import block clean; benchmarks are imported
# lazily inside the benchmark commands below.
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


@click.group()
@click.version_option(__version__)
def cli():
    """DevGuard-Agent: autonomous testing and bug repair agent."""
    pass


@cli.command()
@click.option("--data-dir", default=None, help="Directory for workspace and database.")
def init(data_dir: str | None):
    """Initialize local configuration, database and directory layout."""
    settings = get_settings()
    if data_dir:
        settings.data_dir = Path(data_dir)
        settings.database_url = f"sqlite+aiosqlite:///{settings.data_dir / 'devguard.db'}"
    init_db(settings)
    asyncio.run(create_all())
    settings.ensure_dirs()
    click.echo(f"Initialized DevGuard-Agent {__version__}")
    click.echo(f"  data dir : {settings.data_dir.resolve()}")
    click.echo(f"  database : {settings.database_url}")
    click.echo(f"  mode     : {'mock' if settings.is_mock_mode else 'real'}")


@cli.command()
def doctor():
    """Diagnose Python, Node, Git, Docker, database and model configuration."""
    settings = get_settings()
    checks: list[tuple[str, bool, str]] = []

    checks.append(("Python", sys.version_info >= (3, 11), sys.version.split()[0]))

    node = shutil.which("node")
    checks.append(("Node.js", bool(node), "found" if node else "missing"))

    git = shutil.which("git")
    checks.append(("Git", bool(git), "found" if git else "missing"))

    docker = shutil.which("docker")
    docker_ok = False
    if docker:
        try:
            docker_ok = subprocess.run(
                ["docker", "info"], capture_output=True, timeout=10
            ).returncode == 0
        except Exception:
            docker_ok = False
    checks.append(("Docker daemon", docker_ok, "available" if docker_ok else "unavailable"))

    img_ok = False
    if docker_ok:
        try:
            img = subprocess.run(
                ["docker", "image", "inspect", settings.sandbox_image],
                capture_output=True, timeout=10,
            )
            img_ok = img.returncode == 0
        except Exception:
            img_ok = False
    checks.append(("Sandbox image", img_ok, settings.sandbox_image if img_ok else f"missing: {settings.sandbox_image}"))

    checks.append(("LLM API key", not settings.is_mock_mode, "configured" if not settings.is_mock_mode else "not configured (mock mode)"))
    checks.append(("Embedding", settings.embedding_enabled, "enabled" if settings.embedding_enabled else "disabled (keyword-only fallback)"))

    click.echo("DevGuard-Agent doctor")
    click.echo("=" * 50)
    for name, ok, detail in checks:
        click.echo(f"  [{'OK' if ok else '!!'}] {name:16} {detail}")
    failed = [n for n, ok, _ in checks if not ok]
    if failed:
        click.echo("")
        click.echo("Suggestions:")
        if "Docker daemon" in failed or "Sandbox image" in failed:
            click.echo("  - Start Docker and build the test image: docker build -f docker/Dockerfile.test -t devguard-test-runtime:0.1.0 .")
        if "LLM API key" in failed:
            click.echo("  - Set OPENAI_API_KEY and llm_provider=openai_compatible for real Agent runs; mock mode still works.")
    return 0 if not failed else 1


@cli.group()
def task():
    """Agent task management."""
    pass


@task.command("run")
@click.argument("repository_id")
@click.option("--goal", required=True, help="Natural-language task goal.")
@click.option("--commit", default=None, help="Base commit to analyze.")
def task_run(repository_id: str, goal: str, commit: str | None):
    """Create and run an agent task."""
    settings = get_settings()
    init_db(settings)

    async def run():
        await create_all()
        factory = get_session_factory()
        async with factory() as session:
            from app.services.task_service import TaskService
            svc = TaskService(settings)
            try:
                t = await svc.create_task(session, repository_id, goal, commit)
            except ValueError as exc:
                click.echo(f"Error: {exc}", err=True)
                return 1
            result = await svc.run_task(session, t)
            await session.commit()
            click.echo(f"Task {result['task_id']} finished")
            click.echo(f"  status : {result['status']}")
            click.echo(f"  mode   : {result['mode']}")
            click.echo(f"  steps  : {result['steps']}")
            return 0

    sys.exit(asyncio.run(run()))


@task.command("status")
@click.argument("task_id")
def task_status(task_id: str):
    """Show task status and report."""
    settings = get_settings()
    init_db(settings)

    async def run():
        factory = get_session_factory()
        async with factory() as session:
            from app.services.task_service import TaskService
            svc = TaskService(settings)
            t = await svc.get(session, task_id)
            if t is None:
                click.echo("Task not found", err=True)
                return 1
            click.echo(f"Task {t.id}: {t.status} (mode={t.mode}, steps={t.step_count})")
            if t.final_report:
                click.echo(t.final_report[:2000])
            return 0

    sys.exit(asyncio.run(run()))


@cli.group()
def repo():
    """Repository management."""
    pass


@repo.command("import")
@click.argument("source")
@click.option("--name", default=None, help="Display name.")
@click.option("--commit", default=None, help="Commit SHA to pin.")
def repo_import(source: str, name: str | None, commit: str | None):
    """Import a local path or GitHub https URL."""
    settings = get_settings()
    init_db(settings)

    source_type = "github" if source.strip().startswith("https://github.com/") else "local"
    display_name = name or Path(source).name or "repository"

    async def run():
        await create_all()
        factory = get_session_factory()
        async with factory() as session:
            svc = RepositoryService(settings)
            try:
                obj = await svc.import_repository(
                    session, display_name, source_type, source, commit
                )
            except ImportError_ as exc:
                click.echo(f"Import failed: {exc}", err=True)
                return 1
            await session.commit()
            summary = svc.inspect(obj)
            click.echo(f"Imported repository {obj.id}")
            click.echo(f"  commit   : {obj.default_commit}")
            click.echo(f"  workspace: {obj.workspace_path}")
            click.echo(f"  python files: {summary['python_files']}, symbols: {summary['total_symbols']}, tests: {summary['test_files']}")
            return 0

    sys.exit(asyncio.run(run()))


@repo.command("index")
@click.argument("repository_id")
def repo_index(repository_id: str):
    """Show AST structure summary for an imported repository."""
    settings = get_settings()
    init_db(settings)

    async def run():
        factory = get_session_factory()
        async with factory() as session:
            svc = RepositoryService(settings)
            obj = await svc.get(session, repository_id)
            if obj is None:
                click.echo("Repository not found", err=True)
                return 1
            import json

            click.echo(json.dumps(svc.inspect(obj), indent=2))
            return 0

    sys.exit(asyncio.run(run()))


@cli.group()
def benchmark():
    """Algorithm evaluation: datasets, baselines, ablation (stub mode)."""
    pass


@benchmark.command("validate-dataset")
@click.option("--split", default="dev", type=click.Choice(["dev", "test"]))
def benchmark_validate_dataset(split: str):
    """Validate dataset structure and ground truth (no LLM)."""
    from benchmarks.runners.runner import validate

    report = validate(split)
    click.echo(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["valid"] else 1


@benchmark.command("run")
@click.option("--split", default="dev", type=click.Choice(["dev", "test"]))
@click.option("--suite", default="all",
              type=click.Choice(["all", "smoke", "repair", "localization"]),
              help="smoke = one method on one task.")
@click.option("--method", multiple=True, help="Filter to specific method names.")
@click.option("--source-root", default=None,
              help="Root with buggy source (default: examples/buggy_projects/calculator).")
@click.option("--run-id", default=None, help="Override run id (for resume/repeat).")
def benchmark_run(split: str, suite: str, method: tuple[str, ...],
                  source_root: str | None, run_id: str | None):
    """Run an evaluation; all methods share the independent evaluator."""
    from benchmarks.runners.runner import run_benchmark

    src = Path(source_root) if source_root else _REPO_ROOT / "examples" / "buggy_projects" / "calculator"
    from benchmarks.baselines.methods import ALL_METHODS
    methods = list(method) if method else [m().name for m in ALL_METHODS]
    if suite == "smoke":
        methods = methods[:1]
    try:
        out = run_benchmark(split, src, methods=methods, run_id=run_id)
    except ValueError as exc:
        click.echo(f"Benchmark error: {exc}", err=True)
        return 1
    click.echo(f"run_id   : {out['run_id']}")
    click.echo(f"artifacts: {out['output_dir']}")
    for name, metrics in out["summary"].items():
        click.echo(f"  {name:14} success={metrics.get('repair_success_rate')} "
                   f"top1={metrics.get('top1_accuracy')} mrr={metrics.get('mrr')}")
    click.echo("NOTE: rule-based stub mode, NOT real LLM results.")
    return 0


@benchmark.command("report")
@click.argument("run_id")
def benchmark_report(run_id: str):
    """Print the summary of a prior run."""
    from benchmarks.runners.runner import RESULTS_ROOT

    path = RESULTS_ROOT / run_id / "summary.json"
    if not path.exists():
        click.echo(f"No such run: {run_id}", err=True)
        return 1
    click.echo(path.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    cli()
