# DevGuard-Agent

[English](README.md) · [中文](README_zh.md)

**Autonomous Software Testing and Bug Repair Agent based on LangGraph**

DevGuard-Agent is an engineering-grade agent system that imports a Python project, analyses its code, retrieves relevant evidence, runs real tests in a Docker sandbox, localizes defects, proposes candidate patches, and verifies them with regression constraints. It is built for Agent-algorithm research, GitHub portfolio display and technical interviews — not a chatbot or a fixed workflow.

> **Status (v0.4.0 baseline, pre-Release):** backend + LangGraph engine + code RAG + repair engine are implemented and verified. The Web workbench (Phase 6) and evaluation suite (Phase 7) are in progress. Without an LLM API key the system runs in an explicitly-labelled **mock mode**; it never presents mock results as real model experiments.

## Core capabilities

- **Real LangGraph state graph** — 17 nodes with conditional routing; the LLM chooses the next action from a validated tool candidate set. Safety gates (budget, verification, approval) are deterministic program rules.
- **Code intelligence** — AST structural parsing without importing untrusted code; semantic chunking by function/class/module; hybrid retrieval (BM25 + FAISS + RRF) with real file paths, symbols and line numbers; explicit degradation to keyword-only when embeddings are unavailable.
- **Tool registry** — structured argument validation, permission levels, timeouts, side-effect flags, approval requirements and cost accounting. Tools have real implementations backed by files, commands and test records.
- **Sandboxed execution** — pytest runs in a non-root, network-less, read-only, resource-limited container. Sandbox failure never degrades to host execution.
- **Regression-constrained repair** — patches are validated (format/path/syntax), applied to an isolated workspace, retested, checked for new failures and rolled back on failure. 10 acceptance checks; a patch is never marked "fixed" on LLM judgement alone.
- **State persistence & approval** — task/thread state snapshots, pausing/resuming, human approval bound to a patch hash, isolation of task workspaces.
- **Web API + CLI** — FastAPI REST endpoints for repositories, tasks, patches and reports; a CLI sharing the exact same services layer.

## Architecture

```
User (Web / CLI)
      ↓
API layer (FastAPI + REST) ── services (repository / task / retrieval)
      ↓
Agent decision layer (LangGraph graph + conditional router + checkpoints)
      ↓
Code analysis (AST) + Hybrid retrieval (BM25/FAISS/RRF) + Tool registry
      ↓
Tool execution (read/search/test/apply/rollback) + LLM provider abstraction
      ↓
Docker sandbox (non-root, no network, read-only, resource limits)
      ↓
SQLite (repositories, tasks, events, checkpoints, tests, patches, memory, benchmarks)
```

## Offline scripted repair demo (v0.6-dev)

See [Mock repair stage](docs/development/MOCK_REPAIR_STAGE.md) for exact setup and validation limits. The bundled repair example uses a **predefined fixture patch**, never a real model output; baseline and regression execution require Docker. This development snapshot still requires full CI and browser integration validation.

## Quick start

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for full instructions.

```bash
git clone https://github.com/ZJY-HSBL/DevGuard-Agent.git
cd DevGuard-Agent/backend
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Build the isolated test runtime image
docker pull python:3.11-slim
docker build -f ../docker/Dockerfile.test -t devguard-test-runtime:0.1.0 ..

.venv/bin/devguard init
.venv/bin/devguard doctor
.venv/bin/devguard repo import ../examples/buggy_projects/calculator --name calc
.venv/bin/devguard task run <repository-id> --goal "检查边界条件缺陷"
```

Run the API:

```bash
.venv/bin/uvicorn app.main:app --port 8000
# GET http://localhost:8000/api/v1/health
# GET http://localhost:8000/openapi.json
```

Run tests:

```bash
cd backend && .venv/bin/python -m pytest tests/ -q
# 37 passed (v0.4.0 baseline)
```

## Workspace design preview

![Workspace layout preview](docs/design/workspace-preview.png)

[Standalone HTML preview](docs/design/workspace-preview.html) · [Stage notes and validation limits](docs/development/UI_WORKSPACE_STAGE.md)

The preview uses the actual project CSS and clearly labelled sample events. It is **not** a screenshot of the updated Vue/FastAPI runtime. Historical screenshots remain in `docs/screenshots/`. Real LLM calls are deferred. The v0.6 workspace snapshot passed [strict backend and frontend CI](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47331930686); new-stage validation is tracked in [framework stage notes](docs/development/FRAMEWORK_STAGE.md).


## Documentation

- [Architecture](docs/ARCHITECTURE.md) · [Agent design](docs/AGENT_DESIGN.md) · [Algorithms](docs/ALGORITHMS.md)
- [Evaluation](docs/EVALUATION.md) · [Deployment](docs/DEPLOYMENT.md) · [Interview guide](docs/INTERVIEW_GUIDE.md)
- [Status](docs/development/STATUS.md) · [Test report](docs/development/TEST_REPORT.md) · [Decisions](docs/development/DECISIONS.md) · [Roadmap](docs/development/ROADMAP.md) · [Handover](docs/development/HANDOVER.md)

## License

MIT for project code. Third-party dependencies and data retain their own licenses.
