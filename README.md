<div align="center">

<img src="media/hero.svg" alt="reforge. — Repair with evidence. Verify with tests." width="100%">

[English](README.md) · [中文](README_zh.md) · [Architecture](docs/ARCHITECTURE.md) · [Development](docs/development/STATUS.md)

</div>

# Reforge

An evidence-first software repair workspace built with LangGraph, FastAPI and Vue. Formerly DevGuard-Agent, Reforge connects repository inspection, code retrieval, sandboxed testing, candidate patches and human review in a task-first interface.

> **Development preview — framework-first.** Scripted decisions and a predefined repair fixture support offline demonstration. Real LLM generation and semantic embeddings are deliberately deferred. No real-model repair success rate or formal release is claimed.

## What works today

| Capability | Implementation |
| --- | --- |
| Agent orchestration | LangGraph conditional routing, typed tools, execution budgets and persistent checkpoints |
| Code intelligence | AST parsing, BM25, FAISS/RRF framework, traceable source references |
| Repair pipeline | Strict diff validation, Docker-isolated pytest, regression checks, rollback and human approval |
| Task workspace | Task composer, observed execution paths, source evidence, test records, patch review and history |
| Observability | Durable SSE event history, structured logs and guarded task recovery |
| Evaluation | Independent Docker evaluator, two defect fixtures and baseline adapter scaffolding |

## Workspace

Start a task, follow its recorded execution, inspect source evidence, and review candidate patches against actual test results. The execution-path view represents observed node completions, not the full LangGraph topology.

[Browser verification and runtime screenshots](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47339327676) · [Task-first design notes](docs/design/TASK_FIRST.md)

The browser workflow generates screenshots from the running Vue/FastAPI application. Older design previews in the repository are historical, not screenshots of the current interface.

## Architecture

```mermaid
flowchart TD
  U[Task workspace / CLI] --> A[FastAPI services]
  A --> G[LangGraph state machine]
  G --> P[Provider interface]
  G --> R[AST and code retrieval]
  G --> T[Validated tool registry]
  T --> S[Docker sandbox and pytest]
  S --> V[Patch and regression verification]
  V --> H[Human review]
  V -->|Failure / rollback| G
  G --> D[(SQLite checkpoints and events)]
  D --> U
```

## Run from source

Requirements: Python 3.11–3.12, Node.js 22, Git and Docker for target-code execution. The repository name and existing `devguard` CLI remain unchanged for compatibility.

```bash
git clone https://github.com/ZJY-HSBL/DevGuard-Agent.git
cd DevGuard-Agent
docker build -f docker/Dockerfile.test -t devguard-test-runtime:0.1.0 .
cd backend
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
devguard init
devguard doctor
LLM_PROVIDER=scripted python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal, from the repository root:

```bash
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173. Import the bundled repair demo from Projects, choose it on the home page, and select the repair-demo goal. Inspect execution events, actual test results and the candidate diff. Approval records a review decision; the original repository is not modified. For Windows and CLI instructions, see [deployment](docs/DEPLOYMENT.md) and [scripted repair details](docs/development/MOCK_REPAIR_STAGE.md).

## Verification

| Check | Recorded result |
| --- | --- |
| Backend tests | 103 passed, 2 skipped; coverage 73% |
| Frontend tests | 9 passed; typecheck and production build passed |
| Browser smoke | Passed against the local API |
| Docker integration | 10 passed on earlier framework commit e2398c0 |

[Quality CI](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47339327621) · [Browser CI](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47339327676) · [Docker CI](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47333312963)

These are recorded engineering checks, not real-model algorithm results. The Docker sandbox reduces risk but is not an absolute security boundary. The evaluation dataset remains small and baseline adapters are scripted/stub implementations.

## Documentation

- [Architecture](docs/ARCHITECTURE.md) · [Agent design](docs/AGENT_DESIGN.md) · [Algorithms](docs/ALGORITHMS.md)
- [Evaluation](docs/EVALUATION.md) · [Deployment](docs/DEPLOYMENT.md) · [Interview guide](docs/INTERVIEW_GUIDE.md)
- [Status](docs/development/STATUS.md) · [Test report](docs/development/TEST_REPORT.md) · [Decisions](docs/development/DECISIONS.md) · [Roadmap](docs/development/ROADMAP.md) · [Handover](docs/development/HANDOVER.md)
- [Brand assets](media/logo.svg) · [Brand header](media/hero.svg) · [Brand development log](docs/design/BRAND.md)

## License

MIT for project code. Third-party dependencies and data retain their own licenses.
