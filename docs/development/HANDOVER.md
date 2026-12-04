# HANDOVER — 开发交接

> Current development: Reforge v0.8.0-alpha.1 candidate. See [root development log](../../DEVELOPMENT_LOG.md), [changelog](../../CHANGELOG.md), and [release notes](../releases/v0.8.0-alpha.1.md). Older snapshots below are historical. Publication is verified via GitHub Releases, not inferred from this file.

> **Verified v0.7-dev (2026-12-04):** The complete 186-file code snapshot is now on `main`, code commit [`e2398c0`](https://github.com/ZJY-HSBL/DevGuard-Agent/commit/e2398c094a0d6d977b7f767450d8914149a111d7). Strict [quality CI](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47333312784): backend 103 passed, 2 opt-in tests skipped, coverage 73%, Ruff/Mypy passed; frontend 7 passed, typecheck/build passed. [Docker integration](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47333312963): 10 passed. Real LLM and semantic embeddings deliberately remain deferred. The following older development notes are historical.

> **Current stage (v0.7-dev):** [framework stage](FRAMEWORK_STAGE.md). The v0.6 snapshot is on GitHub at `d730a8b` with passing strict backend/frontend CI. Older unpushed/source-state references below are historical; use Git and CI for current status. Real models intentionally deferred.

> 最新接续入口：[MOCK_REPAIR_STAGE.md](MOCK_REPAIR_STAGE.md)。远程 main `df77914` 仅含 CI 路径修复；本地 v0.6-dev ZIP 含完整 UI/修复流程开发，尚待构建和 Docker 联调。以下为历史记录。

> 2026-12-04 update: remote base snapshot `268a756` was uploaded successfully; historical references below to remote `9094e92` are superseded. New workspace stage source changes are documented in [UI_WORKSPACE_STAGE.md](UI_WORKSPACE_STAGE.md). Ten UI routes implemented; full build/CI/E2E pending. Real models intentionally deferred. Older test results below are historical.


> 最近更新：2026-12-03 02:05 GMT+8（第二阶段 Stage A-G 完成）
> 以真实 Git 记录与测试为准；每次开工先读 AGENTS.md / STATUS.md / HANDOVER.md / git log。

## 仓库与分支
- 地址：https://github.com/ZJY-HSBL/DevGuard-Agent
- 默认分支：main；本地工作目录：/workspace/DevGuard-Agent
- 本地 HEAD：`5d0263a`；远程 `origin/main` 仍为 `9094e92`（Initial commit）。

## ⚠️ 推送状态（2026-12-03 重新核验）
- 本地领先远程 **11 个提交**（9094e92 之后全部为本轮真实开发），远程领先 0 → 可快进推送。
- 阻碍：`git push origin main` 无 git 凭证（`could not read Username`）；GitHub MCP 读正常但
  contents 写返回 403。写权限受阻（凭证/集成权限），非网络问题。
- **后续具备正确凭证时**：`git push origin main` 即可（本地提交已就绪，可快进）。
- 可下载备份：`/workspace/DevGuard-Agent-source.zip`（119 文件/260K）与
  `/workspace/DevGuard-Agent-history.bundle`（261K，clone 恢复出 11 提交/119 文件）。
  **注意**：这两份备份创建于 `0040870` 之后、`5d0263a` 之前，需在最终交付前重建。

## 当前代码架构
```
backend/app/
  core/        config(环境变量/密钥不外泄/三模式), security(路径/脱敏/injection), logging
  models/      17 张表(SQLAlchemy), base
  db/          session(异步引擎,create_all)
  schemas/     Pydantic 请求响应(含 provider_mode)
  main.py      health/repos/tasks/patches/report + SSE 流/历史 + cancel/runtime
  analysis/    ast_parser(不 import 目标代码)
  repositories/importer.py(本地/GitHub,固定commit,禁hooks/submodules)
  sandbox/     docker_runner(非root/无网络/只读/资源限制)
  testing/     runner + result_parser(空测试不算成功)
  retrieval/   chunker + embeddings + hybrid(BM25/FAISS/RRF, local_hash 标注非语义)
  repair/      patch_engine(校验/应用/回滚) + verifier(回归约束+测试保护)
  providers/   base(LLMResponse/schema/tool_calls) + scripted(mock) +
               openai_compatible(async/流式/工具/schema/错误分类) + factory(三模式)
  agent/       state + router + graph/builder + nodes + service + events(EventBus) +
               checkpointer(AsyncSqliteSaver) + failure_fingerprint
  services/    repository/task/retrieval + task_manager(后台worker/状态机/取消/重启协调)
  cli/         main.py(init/doctor/repo/task/benchmark)
backend/migrations/  Alembic(初始迁移,upgrade/downgrade实测)
backend/tests/       71 个测试
frontend/            Vue3+TS+Element Plus 工作台 3 页；任务台原生 EventSource 订阅真实 SSE
benchmarks/          独立评测体系：datasets(dev+manifests)/baselines/evaluators/runners/results
                     （stub 模式，非真实 LLM 结果）
examples/buggy_projects/calculator  演示缺陷项目（2 个真实缺陷）
docker/Dockerfile.test  测试运行时镜像
```

## 运行方式
```bash
# 依赖（腾讯镜像需 trusted-host；jsonschema 走官方源保持 TLS）
cd backend && python3 -m venv .venv
.venv/bin/pip install --trusted-host mirrors.tencent.com -e ".[dev]"
# 镜像
docker pull docker.m.daocloud.io/library/python:3.11-slim
docker tag docker.m.daocloud.io/library/python:3.11-slim python:3.11-slim
docker build -f ../docker/Dockerfile.test -t devguard-test-runtime:0.1.0 ..
# 初始化与导入
.venv/bin/devguard init
.venv/bin/devguard repo import ../examples/buggy_projects/calculator --name calc
.venv/bin/devguard task run <repo-id> --goal "检查边界缺陷"
# API
.venv/bin/uvicorn app.main:app --app-dir backend --port 8000
# 测试 / 评测
cd backend && .venv/bin/python -m pytest tests/ -q
.venv/bin/python -m app.cli.main benchmark validate-dataset --split dev
.venv/bin/python -m app.cli.main benchmark run --run-id <id>
```

## 环境配置要求
- 无 API Key → mock 模式（显式标注 `provider_mode=mock`）。真实模式：
  `LLM_PROVIDER=openai_compatible` + `LLM_API_KEY` + `LLM_BASE_URL`；本地模型：
  `LLM_PROVIDER=local_llm` + `LLM_BASE_URL`（无需 key）。真实模式失败不降级 mock。
- Docker 必须从 daocloud 加速器拉镜像；daemon 用 vfs 驱动；无 systemd。
- pip 腾讯镜像需 trusted-host。

## 当前工作完成情况
Phase 0-5 核心 + 第二阶段 Stage A-G。71 测试通过、覆盖率 74%、ruff/mypy 0；
异步任务/SSE/Provider/评测框架/安全加固均真实实现并验证。详见 STATUS.md / TEST_REPORT.md。

## 未解决问题（详见 IMPLEMENTATION_AUDIT.md 复审更新）
1. 无真实 LLM API Key → 真实模型修复闭环、对照/消融实验未验证（Provider 代码就绪）。
2. RAG 无真实语义 Embedding（local_hash 标注 `semantic=False`）。
3. 评测集仅 2 任务、test 集为空、Baseline 为规则桩；未达 20+ 独立任务/真实模型实验。
4. 长期记忆机制未实现。
5. Agent 运行时无独立隐藏测试（验证门标注 `independent_verification=false`）；
   benchmark 评测器已独立，两套机制待统一。
6. 覆盖率 74%（目标 80%）；main/task_service/cli/verifier/builtin 为测试缺口。
7. Web 仅 3 页（总览/仓库/任务），代码浏览/测试中心/补丁审查/知识库/评测/日志/设置未实现。
8. GitHub 远程推送受阻（凭证/集成权限）。

## 下一项最优先工作
配置真实 LLM API Key 后执行真实 Agent 修复闭环与真实模型对照/消融；在此之前扩充评测集、
接入真实语义 Embedding、实现长期记忆、补 Web 页面。

## 后续开发注意事项
- 任何新功能必须配真实验证与测试，禁止伪造；不得将 mock/local_hash/本地提交冒充真实成果。
- 每次开工先读 AGENTS.md / STATUS.md / HANDOVER.md / git log。
- 推送前检查无密钥、无 .env、无大文件；最终交付前重建源码包与 Git Bundle。
