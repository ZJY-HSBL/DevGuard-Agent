# STATUS — 项目开发状态

> Current development: Reforge v0.8.0-alpha.1 candidate. See [root development log](../../DEVELOPMENT_LOG.md), [changelog](../../CHANGELOG.md), and [release notes](../releases/v0.8.0-alpha.1.md). Older snapshots below are historical. Publication is verified via GitHub Releases, not inferred from this file.

> **Verified v0.7-dev (2026-12-04):** The complete 186-file code snapshot is now on `main`, code commit [`e2398c0`](https://github.com/ZJY-HSBL/DevGuard-Agent/commit/e2398c094a0d6d977b7f767450d8914149a111d7). Strict [quality CI](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47333312784): backend 103 passed, 2 opt-in tests skipped, coverage 73%, Ruff/Mypy passed; frontend 7 passed, typecheck/build passed. [Docker integration](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47333312963): 10 passed. Real LLM and semantic embeddings deliberately remain deferred. The following older development notes are historical.

> **Current stage (v0.7-dev):** [framework stage](FRAMEWORK_STAGE.md). The v0.6 snapshot is on GitHub at `d730a8b` with passing strict backend/frontend CI. Older unpushed/source-state references below are historical; use Git and CI for current status. Real models intentionally deferred.

> 2026-12-04 v0.6-dev local snapshot: [Mock repair stage](MOCK_REPAIR_STAGE.md). Remote main `df77914` only contains two fixture-path fixes; full UI/repair changes not pushed. Remote baseline CI 71 passed / 74% coverage (run 47284390125); local snapshot 32 targeted unit checks passed; full backend/frontend/Docker blocked. Real models intentionally deferred.

> 2026-12-04 update: remote base snapshot `268a756` was uploaded successfully; historical references below to remote `9094e92` are superseded. New workspace stage source changes are documented in [UI_WORKSPACE_STAGE.md](UI_WORKSPACE_STAGE.md). Ten UI routes implemented; full build/CI/E2E pending. Real models intentionally deferred. Older test results below are historical.


> 最近更新：2026-12-03 02:05 GMT+8（第二阶段 Stage C/D/E/F/G 完成）
> 本文件以真实 Git 记录、测试执行与运行结果为准，不以文件名/类名推断功能。

## 当前版本 / 阶段
- 版本基线：v0.4.0（尚未创建正式 Release Tag）
- 已完成 Phase 0-5；第二阶段已完成：异步任务执行、真实 SSE、Provider 强化、独立评测框架（stub 模式）、持久化 Checkpointer、修复引擎接入 Agent。
- 仓库：https://github.com/ZJY-HSBL/DevGuard-Agent ，分支 `main`
- 本地 HEAD：`5d0263a`；因无写权限尚未推送，远程仍为 `9094e92`（Initial commit）。

## Git 提交（本轮真实新增，均为本地提交）
- `5d0263a` 安全加固 + Bearer 脱敏修复
- `379bc38` 独立算法评测框架（stub 模式）
- `26458f8` LLM Provider 强化（模式/流式/schema/tool calls）
- `c6f1259` 异步任务执行 + 前端 SSE
- `0040870` SSE 后端事件流（续传/脱敏）
- `e3cbaa7` 持久化 LangGraph Checkpointer
- `45e75da` 修复引擎接入 Agent + lint/type 修复

## 已完成功能（真实代码）
- **后端基础**：FastAPI、17 张表、Alembic 迁移（upgrade→downgrade→upgrade 实测）、
  AST 解析、本地/GitHub 仓库导入（固定 commit）、Docker 隔离 pytest、CLI。
- **Agent 核心**：LangGraph 状态图（16 节点 + 条件路由）、Tool Registry（校验/权限/成本）、
  预算控制、失败分类/指纹/重复抑制、人工审批门、修复引擎接入 `verify_patch`
  （真实 diff 校验→应用→回归→写回状态）。
- **持久化**：官方 `langgraph-checkpoint-sqlite` AsyncSqliteSaver，服务重启后同 thread_id 恢复已验证。
- **异步任务**：`TaskManager` 有界后台 worker（并发上限可配）、显式状态机
  （created/queued/running/cancelling/terminal）、任务取消、重启 orphan 协调为 interrupted；
  `POST /tasks` 提交后立即返回，Agent 在后台执行。
- **SSE**：`EventBus` 单调序号/订阅补发/Last-Event-ID 续传/心跳/脱敏/截断；
  `GET /api/v1/tasks/{id}/events` 与 `/events/history`；真实运行时 25 个节点/工具事件实时到达终态已验证。
- **Provider**：`mock`（scripted，显式标注）/ `remote_llm` / `local_llm` 三模式，
  async httpx、function calling 解析、JSON-Schema 校验、流式响应、token 统计、
  错误分类与有限重试；真实模式初始化失败不静默降级为 mock。
- **RAG**：AST 分块、BM25、FAISS、RRF、源码引用、增量索引；FAISS 使用 `local_hash`
  演示 embedding，明确标注 `semantic=False`，**无真实语义 Embedding**。
- **评测框架**：`benchmarks/` 独立评测器（自带补丁应用 + 隐藏测试子进程执行），
  5 个 Baseline（stub 规则）、修复成功率/Top-K(符号级)/MRR/效率指标、CLI、
  dev 集 2 个真实缺陷任务 + gold patch 独立验证通过。**当前为 stub 模式，非真实 LLM 结果。**
- **Web 前端**：Vue3 + TS + Element Plus；总览/仓库/任务工作台；任务台通过原生 EventSource
  订阅真实 SSE，实时显示节点/工具轨迹、状态标签、取消按钮；typecheck/build 通过。

## 本轮重跑真实数据（2026-12-03）
| 项目 | 真实结果 |
|---|---|
| 后端测试 | `pytest tests/ -q` → **71 passed in 17.7s** |
| 覆盖率 | `--cov=app` → **TOTAL 74%**（前次 49%） |
| ruff / mypy | ruff All checks passed；mypy Success（59 文件） |
| 前端 | `npm ci` + typecheck + build 通过 |
| SSE 实时 | 真实导入示例仓库 + 后台任务，25 事件流至 task_completed，POST 0.03s 返回 |
| gold patch 独立验证 | 2/2 任务 `independently_verified`（隐藏测试全通过） |
| Benchmark stub 全量 | full-003：5 方法全部 success=1.0；ours top1=1.0，其余 top1=0（符号级定位差异） |

## 环境阻塞 / 已知限制（未标记为完成）
- **无真实 LLM API Key**：全部 Agent 运行为明确标注的 mock 模式；真实模型修复成功率未验证。
- **Embedding 非语义**：local_hash 演示，无 BGE/Sentence-Transformers 真实语义检索。
- **评测规模**：dev 集仅 2 个任务、test 集为空、Baseline 为规则桩；未达 20+ 独立任务/真实模型实验。
- **消融实验**：具备组件开关代码基础，未用真实模型跑完整消融。
- **长期记忆**：尚未实现可查询的历史修复经验库。
- **GitHub 推送**：无 git 凭证 / MCP 403，远程仍为初始提交；已交付可下载备份。
- **覆盖率缺口**：main.py 42%、task_service.py 37%、cli 0%、verifier 34%、builtin tools 42%。
- **SSE 历史跨重启**：EventBus 为进程内；进程重启后历史事件需从 DB 重建（当前仅内存补发）。

## 当前优先级
1. 配置真实 LLM API Key 后执行真实 Agent 修复闭环与真实模型对照/消融实验。
2. 扩充评测数据集至 20+ 独立任务，划分 dev/test 并做质量检查。
3. 接入真实语义 Embedding（BGE 小模型），标注 `bm25_faiss_semantic`。
4. 长期记忆机制与评测任务间记忆隔离。
5. 获得写权限后推送并提交授权版本 Tag/Release。

## 下一阶段任务
见 ROADMAP.md。每个阶段完成后更新本文件、TEST_REPORT.md、HANDOVER.md。
