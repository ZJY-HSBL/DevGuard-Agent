# Framework stage — v0.7-dev

> **Verified v0.7-dev (2026-12-04):** The complete 186-file code snapshot is now on `main`, code commit [`e2398c0`](https://github.com/ZJY-HSBL/DevGuard-Agent/commit/e2398c094a0d6d977b7f767450d8914149a111d7). Strict [quality CI](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47333312784): backend 103 passed, 2 opt-in tests skipped, coverage 73%, Ruff/Mypy passed; frontend 7 passed, typecheck/build passed. [Docker integration](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47333312963): 10 passed. Real LLM and semantic embeddings deliberately remain deferred. The following older development notes are historical.

Current development is offline-first: real LLM and semantic embeddings are deferred by user choice. No official release tag.

- Integrated the v0.6-dev UI/repair snapshot into `feat/framework-workspace`, commit `d730a8b`, 179 files, 70 cumulative changes verified by blob SHA. GitHub Actions run `47331930686` passed backend lint/types/tests and frontend types/tests/build.
- Durable SQLite SSE event journal: per-task monotonic sequence allocated atomically, append before fan-out, cursor replay across restarts, sanitized payload. Single-process controller; the application DB's legacy tool-event table is separate, not a replay source. Historical events before this stage are not backfilled.
- Explicit interrupted-task resume checks checkpoint identity, base commit, repository path, goal and provider mode. Pure state-node checkpoints can resume; pending side-effectful execution is refused. Human-review checkpoints are restored to waiting, never automatically approved. Shutdown and startup reconciliation record interruption. Full restart/approval integration requires CI/Docker verification.
- Version-scoped review metadata persisted in existing memory_records table after review, with exact project/version filtering. Not automatic patch reuse or learned model memory.
- Benchmark catalog exposes visible task IDs/difficulty and five stub method names only. Strict diff evaluation protects test/config paths and uses Docker for hidden and regression tests, with no host fallback; corrected malformed average gold-patch header. Rule stubs report zero actual model/tool calls. Historical `full-003` remains a labelled legacy run, not a new result. Two dev tasks; test split empty.
- Ten-page UI retained, with checkpoint resume action, event cursor, review history and benchmark catalog.
- Local standalone tests: 49 passed, 1 skipped (Docker required); Python 3.13.5 is outside locked runtime range, LangGraph/aiosqlite/structlog and Docker not installed. Full CI and Docker integration must be checked against the new commit. No actual model calls.

Next gates: inspect CI for this stage, complete real browser integration and Docker regression tests, expand benchmark datasets and executable adapter implementations when appropriate. No API key required for the current development phase.
