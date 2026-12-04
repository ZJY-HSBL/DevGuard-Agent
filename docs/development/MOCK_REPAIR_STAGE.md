# Mock repair stage (v0.6-dev, 2026-12-04)

## Scope and evidence
- Continues the v0.5-dev UI snapshot; no real LLM or semantic embedding configured or invoked. No release tag.
- A separate `calculator_repair` fixture includes a visible failing test for `average([])`. Explicit goal `演示：修复 average 空输入缺陷`, exact SHA-256 fixture contents and recorded failed test are required for the predefined patch. It is `scripted_fixture`, not an LLM result. Existing calculator/benchmark fixture remains unchanged.
- Strict text diff parser supports edits to existing UTF-8 Python files only, checks hunk counts/offsets/context before any write, rejects renames, binary changes, new/deleted files and protected test/config files. No fuzzy apply. Failed verification rolls back; skipped/disappeared tests do not count as fixed. Independent validation is not claimed.
- Fixed Docker wrapper vs pytest exit-status handling; a failed pytest suite must not look like exit 0. Docker remains mandatory for target-code execution; no host fallback.
- Review API requires current verified candidate, matching task/base commit/diff hash, and checkpoint paused at human_review. Approval/rejection resumes that graph to a terminal report without applying anything to the original repository. Waiting approval survives startup reconciliation with persistent checkpoints. Added compare-and-set cancellation/review transition guard. Cross-store crash consistency and full concurrent API execution remain to be tested.
- UI keeps ten pages and the v0.5-dev design. Demo import and goal shortcut, explicit patch provenance, review terminal state are wired in source. No new runtime screenshots: the v0.5-dev preview remains a labelled design preview.
- Added manually triggered `demo-integration.yml` and `tests/test_demo_docker.py`, intended to exercise actual sandbox testing, patch verification and approval after a fresh service instance. **Not run in this environment.**
- Remote main: `df77914eebdbeed2c90a11c546b9c68f77bf5012` contains ONLY the portable fixture path corrections in two test files, not the v0.5/v0.6 UI and repair changes. This snapshot is still unpushed; do not describe it as a remote release.

## Remote baseline CI (this run)
- Commit `df77914`: GitHub Actions run `47284390125`, conclusion success; 71 passed and coverage 74%. Real-model job skipped. This result belongs only to the remote baseline with path fixes, not this development snapshot.

## Local validation (this run)
- `cd backend && PYTHONPATH=. python -m pytest --noconftest tests/test_mock_fixture.py tests/test_security.py tests/test_analysis.py tests/test_failure_fingerprint.py -q`: **32 passed**. These exercise the new pure diff/fixture logic and existing independent checks; test evidence used for the fixture gate is unit-test input, not a Docker result.
- `pytest tests/ -q --collect-only`: 13 collection errors because required dependencies (including structlog/LangGraph) are unavailable. Python 3.13.5 is outside project requirements (3.11–3.12).
- `npm run typecheck` and `npm run build`: blocked by missing vue-tsc; npm registry DNS unavailable. Docker binary absent. Full integration, real test counts for repair, approval API and frontend production build not yet verified.

## Intended demo (after installing dependencies)
1. From repository root: `docker build -f docker/Dockerfile.test -t devguard-test-runtime:0.1.0 .`.
2. Python 3.11 or 3.12, from `backend/`: `python -m pip install -e '.[dev]'` then `LLM_PROVIDER=scripted python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`.
3. Node 22, from `frontend/`: `npm ci` then `npm run dev`.
4. Repositories → Import repair demo; Tasks → select imported fixture and fill the demo goal. Inspect live trace, real tests, candidate diff and review. Expected acceptance: baseline 3 pass/1 fail, regression 4 pass, review pending → terminal after decision, source unchanged. These are **acceptance expectations, not measured results**.
5. From `backend/`: `DEVGUARD_RUN_DOCKER_DEMO=1 python -m pytest tests/test_demo_docker.py -q`.

## Next gate
- Apply cumulative snapshot to a feature branch, run strict CI, Docker integration and browser E2E; fix failures before merging.
- Durable SSE history across service restarts; explicit interrupted-task resume, not just approval. Improve recovery strategy and real baseline evaluation adapters with model calls disabled. Protect independent evaluator (currently subprocess-based) before running third-party tasks.
- Retain actual model provider and semantic embedding interfaces for later integration. No API key required for the current development phase.
