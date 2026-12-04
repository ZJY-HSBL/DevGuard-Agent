# IMPLEMENTATION_AUDIT — 实现审计报告

> 审计时间：2026-12-02 15:25 GMT+8（第二阶段 Stage B）
> **本轮复审更新：2026-12-03 02:05 GMT+8（Stage C/D/E/F/G，HEAD 5d0263a）** — 见文末「复审更新」。
> 审计原则：以**本轮真实运行的源码、Git 记录、测试与命令输出**为准，不沿用上一轮结论，不以文件名/类名推断功能。
> 状态取值：已实现且已验证 / 已实现但未验证 / 部分实现 / 仅有接口或占位 / 尚未实现 / 环境阻塞。

## 0. 本轮核验基线（真实数据）

| 核验项 | 真实结果 |
|---|---|
| Git 分支 | `main`，HEAD `90662cd`，本地领先 `origin/main` 4 个提交 |
| 本地提交 | `fd618cf`, `3ce88fd`, `d38061f`, `90662cd`（全部真实存在） |
| 远程提交 | `9094e92`（Initial commit），领先 0 |
| 跟踪文件 | 112；后端源码 56、测试 7、迁移 1、前端源码 9、截图 3 |
| 后端测试（本轮） | `pytest tests/ -q` → **37 passed in 1.84s** |
| 覆盖率（本轮） | **TOTAL 49%**（核心模块 main/cli/task_service/verifier/importer/docker_runner 覆盖率 0%） |
| ruff（本轮） | **16 errors**（12 可自动修复） |
| mypy（本轮） | **2 errors**（`app/agent/router.py:36,142` 返回类型 Literal 不匹配） |
| 数据库迁移（本轮） | upgrade→downgrade→upgrade 全通过，17 表 |
| Docker（本轮） | 镜像重建成功；TestRunner 真跑 pytest：collected=3 passed=3，非 root/network=none |
| 前端（本轮） | npm ci 成功；`npm test` 3 passed；`npm run build` 通过；npm audit 4 漏洞（1 moderate/1 high/2 critical，均为开发工具） |

## 1. 十项重点检查（指令第 10 节）

| # | 检查项 | 状态 | 证据 / 说明 |
|---|---|---|---|
| 1 | Agent 是否真的调用 LangGraph | **已实现且已验证** | `app/agent/graph/builder.py:50` `builder=StateGraph(AgentState)`，`:91` `compile(checkpointer, interrupt_before=["human_review"])`；上一轮 mock 21 步流转；本轮测试 `test_agent.py` 覆盖图编译。 |
| 2 | Provider 是否真的调用大模型 | **已实现但未验证** | `app/providers/openai_compatible.py:74` `self._client.post("/chat/completions", ...)` 真实 httpx 调用存在；但当前无 API Key，`factory.py` 走 `scripted` mock。真实远端调用本轮无法验证（环境阻塞）。 |
| 3 | 工具是否真的执行 | **已实现且已验证** | `ToolRegistry` + `app/tools/builtin.py` 11 个工具；`test_agent.py` 验证 registry 参数校验；本轮 TestRunner 真跑 Docker pytest、retrieve_code_chunks 真检索。 |
| 4 | 补丁生成节点是否真正产生 Diff | **部分实现** | `execution_nodes.py:189` `parsed.get("unified_diff","")` 能从模型结构化输出提取 diff；但 scripted provider 默认产生**空 diff**，`:220` 验证门因此判定 `passed=False`。真实 diff 需真实模型。 |
| 5 | 修复引擎是否接入 Agent 状态图 | **已实现且已验证（本轮修复）** | 审计初发现 `verify_patch` 未调用修复引擎。本轮新增 `make_verify_patch(settings, engine, verifier)` 工厂并注入 `PatchVerifier`，真实 diff 走：校验→隔离工作区应用→重测→回归对比→写回 `verification_results`。真实集成验证：`engine_invoked=True, fixed=1, new=0, passed=True`；新增 3 个单测（`test_verify_wired.py`）。 |
| 6 | 回归验证是否接入 Agent 决策 | **已实现且已验证（本轮修复）** | `router.route_after_verify` 读取 `verification_results[-1].passed`（含真实回归结果 `new_failures`/`fixed_failures`）决定接受/恢复/重规划，形成真实反馈闭环。 |
| 7 | 任务失败是否真实触发重新规划 | **已实现且已验证** | `router.route_after_observe/route_after_verify` → `recover_from_failure` → `replan_task`；`test_agent.py` 验证路由；上一轮 mock 闭环实际走到恢复/重规划。 |
| 8 | 人工审批是否真正控制补丁应用 | **部分实现** | `builder.py:91` `interrupt_before=["human_review"]` 真中断；`/api/v1/tasks/{id}/approve` 存在；但补丁应用不在状态图内（见 #5），审批目前控制的是"是否继续 finalize"，非"是否应用补丁"。 |
| 9 | 数据库是否真正持久化任务状态 | **已实现且已验证** | `models/entities.py` 17 表含 `tasks`/`task_events`/`test_runs`/`patches`；`task_service.py` 写库；上一轮 tasks API 报告/补丁列表 HTTP 200 且数据真实。 |
| 10 | Checkpointer 是否支持服务重启恢复 | **已实现且已验证（本轮修复）** | 审计初为 `InMemorySaver`。本轮安装官方 `langgraph-checkpoint-sqlite==3.1.3`，新增 `PersistentCheckpointer`（`agent/checkpointer.py`）用 `AsyncSqliteSaver`；AgentService 默认持久化、懒初始化、`aclose()` 关闭。测试 `test_checkpoint_persistence.py`：全新 saver+graph 连同一 DB 恢复 `x=1`；完整 AgentService 关闭重启后同 thread_id 恢复 step_count 一致、不重复执行（42 测试通过）。 |
| 11 | RAG 是否具有真正的语义检索能力 | **部分实现** | BM25 真检索；FAISS 用 `local_hash` embedding（确定性哈希，非语义），已显式标注 `semantic=False`/`mode=bm25_faiss_hash_demo`。**无真实语义 Embedding**。 |
| 12 | 前端是否真实读取后端数据 | **已实现且已验证** | `frontend/src/api/index.ts` 走 REST；3 张 Playwright 真实截图显示真实仓库数/健康状态/mock 标识。 |
| 13 | SSE 是否真正实现 | **尚未实现** | 全仓 grep `StreamingResponse`/`text/event-stream`/`EventSource` 无匹配（仅注释/无关命中）。任务执行仍为同步 HTTP 等待，**无实时事件流**。 |
| 14 | 算法评测是否已有可运行代码 | **尚未实现** | 无 `benchmarks/` 目录，无 Baseline/评测器/数据集。 |
| 15 | README 是否存在夸大或与事实不符 | **基本相符，需小幅修正** | README 声明 "repair engine implemented and verified" 与审计 #5 冲突（引擎独立验证通过但未接入 Agent）；需在 README 明确"补丁引擎已验证但尚未接入 Agent 自主闭环"。其余 mock/语义标注诚实。 |

## 2. 其余功能状态汇总

| 功能 | 状态 |
|---|---|
| FastAPI / Pydantic / SQLAlchemy / SQLite / Alembic | 已实现且已验证 |
| 仓库导入（本地/GitHub、固定 commit） | 已实现且已验证（importer.py 覆盖率 0% 是测试缺口，非功能缺失） |
| AST 静态解析（不 import 目标代码） | 已实现且已验证 |
| Docker 隔离 pytest（非 root/无网络/只读/资源限制） | 已实现且已验证（本轮实测） |
| CLI（init/doctor/repo/task） | 已实现且已验证（cli/main.py 覆盖率 0% 是测试缺口） |
| 失败分类/指纹/重复抑制 | 已实现且已验证（test_failure_fingerprint.py） |
| 持久化 Checkpointer（服务重启） | 尚未实现（InMemorySaver） |
| 长期记忆机制 | 尚未实现 |
| 异步任务管理 / 任务取消 / 状态机 | 尚未实现（POST /tasks 同步阻塞，main.py:145 `await service.run_task`） |
| 真实语义 Embedding | 尚未实现（环境阻塞：无模型/API） |
| Web 页面（代码浏览/测试中心/补丁审查/知识库/评测/日志/设置） | 尚未实现（仅 3 页：总览/仓库/任务） |
| 独立验证测试集 | 尚未实现（无隐藏测试） |
| GitHub Actions | 已实现（backend.yml），未验证（无 CI 运行环境） |
| GitHub 远程推送 | 环境/权限阻塞（git push 无凭证；MCP 403） |

## 3. 本轮文档不一致核验结论

| 文档 | 声称 | 真实情况 | 处理 |
|---|---|---|---|
| HANDOVER.md | 本地仅 2 个提交；前端未创建 | 4 个提交；前端已建 3 页 | 需修正 |
| HANDOVER.md | 无独立隐藏测试集 | 属实 | 保留 |
| SESSION_SUMMARY.md | 本地 3 个提交 | 实际 4 个 | 需修正 |
| STATUS.md | Phase 6 核心已建、评测未实现 | 属实 | 保留并补充本轮数据 |
| 多处 | "内存 checkpoint 恢复"与"服务重启恢复"混谈 | 需明确区分 | 已在 #10 明确 |

## 4. 审计结论

项目**工程骨架扎实、核心算法模块真实存在**，但存在三个关键未完成闭环：
1. **修复引擎未接入 Agent 自主闭环**（#5）——最重要，直接影响"真实自主修复"验收。
2. **Checkpointer 不支持服务重启恢复**（#10）。
3. **SSE 实时事件流缺失**（#13）。

### 审计后已关闭（本轮）
- #5/#6 修复引擎接入 Agent verify_patch（真实回归结果进入决策）。
- #10 持久化 Checkpointer（官方 AsyncSqliteSaver，服务重启恢复已验证）。
- ruff 16→0、mypy 2→0、npm audit 4→0；测试 37→42。

另有质量债务：ruff 16 错、mypy 2 错、覆盖率 49%（目标 80%）、npm 4 漏洞。
无真实 LLM/Embedding、无独立评测集、远程推送受阻均为环境/权限阻塞，如实记录。

---

## 复审更新（2026-12-03，HEAD 5d0263a）

本轮在 Stage C/D/E/F/G 逐项关闭审计缺口，以下状态覆盖上文旧结论（以本轮真实数据为准）。

| # | 检查项 | 本轮状态 | 证据（真实） |
|---|---|---|---|
| 2 | Provider 真调用大模型 | **代码已实现，真实调用环境阻塞** | 新增 async httpx、function calling 解析、JSON-Schema 校验、流式、token 统计、错误分类、三模式标注；mock transport 测试覆盖。真实 API Key 仍缺失，未做付费真实调用。 |
| 10 | Checkpointer 服务重启恢复 | **已实现且已验证** | 官方 AsyncSqliteSaver；同 thread_id 关闭重启恢复测试通过。 |
| 11 | RAG 真实语义检索 | **部分实现（未变）** | local_hash 仍标注 `semantic=False`；无 BGE/Sentence-Transformers，真实语义 Embedding 环境阻塞。 |
| 12 | 前端真实读取后端数据 | **已实现且已验证** | REST + 原生 EventSource；任务台实时展示节点/工具轨迹。 |
| 13 | SSE 真正实现 | **已实现且已验证** | EventBus 序号/补发/续传/脱敏/心跳；端到端实测 25 事件实时到达终态，POST 0.03s 返回（异步任务）。 |
| 14 | 算法评测可运行 | **已实现（stub 模式）** | benchmarks/ 独立评测器 + 5 Baseline + 指标 + CLI；gold patch 2/2 独立验证通过；full-003 原始结果落盘。规则桩 ≠ 真实 LLM 结果。 |

### 本轮新关闭的关键缺口
- **异步任务执行（审计 #25）**：原 `POST /tasks` 同步阻塞，SSE 只能回放。新增 `TaskManager`
  有界后台 worker + 状态机 + 取消 + 重启协调；POST 提交后立即返回。
- **状态持久化 bug**：后台任务状态仅 flush 未 commit，导致状态机读取为 created → 队列/运行/终态从不落库；已全部改为 commit。
- **资源泄漏 bug**：AgentService 的 aiosqlite 连接未关闭导致 pytest 进程 60s 不退出；`aclose()` 在任务结束时调用，进程正常退出。
- **SSE 认证续传**：支持 `Last-Event-ID` 请求头，原生 EventSource 断线重连无缺口。
- **安全 gap**：`redact()` 新增 Bearer token 脱敏；新增 6 项安全加固测试。

### 本轮真实质量数据
- 后端测试 42 → **71 passed**；覆盖率 49% → **74%**；ruff 0；mypy 0。
- 前端 typecheck + build 通过；npm audit 0。
- 本地提交链：0040870 → c6f1259 → 26458f8 → 379bc38 → 5d0263a（均本地，未推送）。

### 仍未关闭 / 阻塞（不得标记为完成）
- 真实 LLM 自主修复闭环（无 API Key；Provider 代码就绪但真实模型未调用）。
- 真实语义 Embedding、长期记忆、20+ 评测任务与真实模型对照/消融实验。
- 独立隐藏测试在 Agent 侧仍缺失（benchmark 评测器已独立，但 Agent 运行时验证门仍标注
  `independent_verification=false`）；两套机制需在未来统一。
- GitHub 远程推送（无凭证 / MCP 403）；已交付可下载源码包 + Git Bundle。
- 覆盖率未达 80% 目标（74%）；CLI/main/task_service/verifier/builtin 为测试缺口。
