# Workspace stage — framework first (2026-12-04)

Base: remote snapshot `268a756` / v0.4.0 development baseline. No new release tag.

## Scope
- Keep existing LangGraph, provider, retrieval, Docker, SQLite, and Vue architecture. No real LLM, remote embedding, paid requests or model download in this stage.
- Default scripted provider; remote/local interfaces remain opt-in, explicit environment configuration. Settings UI reads sanitized runtime config and saves a **browser-only, non-secret draft**. It does not activate a provider.
- Ten workspace routes; dark/light themes; shared design system; responsive three-column execution workspace, SSE timeline, source highlighting, unified and side-by-side diff, test records, AST search, stored benchmark results, event filtering and export.
- API projections: bundled demo import, inventoried Python source read, persisted test runs/cases, runtime settings, stored stub benchmark summaries. No evaluator execution via UI.
- Async and CLI result persistence shared; bind validation records to patch hashes; terminal SSE emitted after database commit by background worker; SSE id sent for native reconnect. Mock empty patches cannot be accepted. Review records do not automatically write back or resume a graph.
- Fix hardcoded fixture paths in SSE/checkpoint tests, add frontend CI, remove `|| true` from CI. Preserve npm integrity/version pins, replace old HTTP mirror tarball URLs with HTTPS registry URLs. New imports receive independent workspace paths.

## Evidence and limitations
- Targeted local pytest: 15 passed (security, AST analysis, failure fingerprint; `--noconftest` because full environment is not installed).
- Python AST syntax parse of all backend and benchmark files passed. Global TypeScript transpile syntax check passed; Vue template tag structure checked (not Vue compiler/type check). New test files added; their full execution is pending.
- Browser preview `docs/design/workspace-preview.html` shares app CSS and bundled example source. Chromium rendered it, tab and theme interactions checked. **Preview is not a screenshot of a running Vue/FastAPI system**, sample events are explicitly labelled.
- Full build/test blocked locally: npm registry DNS unavailable, Python 3.13 (project requires 3.11–3.12), LangGraph/structlog/aiosqlite missing, no Docker. Do not claim CI, new endpoints, end-to-end execution, or frontend production build passed until verified in a supported environment.
- Current implementation is local single-user. SSE history across service restart, verified-patch approval resume, real patch generation, long-term memory, real semantic embeddings, safe independent benchmark execution and expanded datasets remain pending. Do not expose the local backend to the public internet.

## Next gate
1. Apply this change set to the GitHub snapshot; run the full CI on supported runtime and fix any errors.
2. Start backend in `scripted` mode and build Docker test image; start Vue. Exercise demo import, task, code, events, reports, patch rejection, test view, settings, both themes. Capture actual screenshots only after these checks.
3. Add a separately labelled deterministic fixture repair demonstration (real Docker validation, no LLM) and complete approval-resume and durable event replay before model integration.
