# TEST REPORT — 真实测试报告

> 2026-12-04 update: remote base snapshot `268a756` was uploaded successfully; historical references below to remote `9094e92` are superseded. New workspace stage source changes are documented in [UI_WORKSPACE_STAGE.md](UI_WORKSPACE_STAGE.md). Ten UI routes implemented; full build/CI/E2E pending. Real models intentionally deferred. Older test results below are historical.


> 最近更新：2026-12-03 02:05 GMT+8
> 原则：所有数字来自本轮真实命令输出，不沿用上一轮结论。

## 本轮执行命令与结果（2026-12-03）

### 后端
```bash
cd backend
.venv/bin/python -m pytest tests/ -q
# 71 passed in 17.7s

.venv/bin/python -m pytest tests/ --cov=app --cov-report=term-missing -q
# TOTAL 3015 stmts, 785 miss, 74%

.venv/bin/ruff check .        # All checks passed!
.venv/bin/mypy app            # Success: no issues found in 59 source files
```

测试分布（71 项）：agent 11 / analysis 4 / checkpoint 2 / failure_fingerprint 4 /
patch_engine 4 / result_parser 2 / retrieval 5 / security 7 / security_hardening 6 /
sse 2 / sse_live 3 / task_manager 4 / verify_wired 3 / providers 7 / benchmarks 7。

### 覆盖率明细（关键模块）
- `app/core/security.py` 90%、`app/core/config.py` 93%
- `app/repair/patch_engine.py` 84%；`app/retrieval/*` 93-98%
- `app/providers/base.py` 96%、`openai_compatible.py` 62%、`scripted.py` 89%
- `app/services/task_manager.py` 74%
- 低覆盖缺口（如实记录）：`app/main.py` 42%、`task_service.py` 37%、`cli/main.py` 0%、
  `repair/verifier.py` 34%、`tools/builtin.py` 42%

### 前端
```bash
cd frontend
npm ci
npm run typecheck     # vue-tsc --noEmit 通过
npm run build         # ✓ built in ~6s（chunk >500kB 警告，非错误）
npm run test          # 3 passed
npm audit             # 0 漏洞
```

### 真实 SSE 端到端（本轮诊断，非 pytest）
- 导入 `examples/buggy_projects/calculator`（固定 commit）。
- `POST /api/v1/tasks` 在 **0.03s** 返回（status=created），证明异步化。
- SSE 收到 25 个事件：`task_queued → task_started → node_completed×N → tool_completed×3 →
  task_completed`，实时到达终态。
- 修复两个真实 bug：任务状态 flush 未 commit（后台读不到）、Agent aiosqlite 连接未关导致进程挂起。

### 独立评测（本轮真实）
- gold patch 独立验证：2/2 任务 `independently_verified`，隐藏测试全通过。
- stub 全量 run `full-003`：5 方法 success=1.0；ours top1=1.0/mrr=1.0，其余 top1=0（符号级定位差异）。
- **注意**：success=1.0 因规则桩直接产出 gold patch，仅证明评测器/流水线正确，**非真实 LLM 能力**。

## 上一轮真实记录（保留，标注来源）

### 数据库迁移（2026-12-02）
```
alembic upgrade head   → 17 表（含 alembic_version）
alembic downgrade base → 仅剩 alembic_version
```
### Docker 隔离执行（2026-12-02）
```
TestRunner.run(calculator) → exit_code=0, collected=3, passed=3, has_tests=True
容器约束：--network none --cap-drop ALL --security-opt no-new-privileges
         --read-only --user 65534:65534 --cpus 1.0 --memory 512m
```
备注：内核不支持 pids-limit（警告，非失败）。本轮未重复执行（无迁移/沙箱代码改动）。

### 真实缺陷修复闭环（2026-12-02）
```
目标：average([]) 抛 ZeroDivisionError → 补丁 if not values: return 0.0
验证：patch_valid✓ patch_applies✓ tests_not_deleted✓ assertions_not_weakened✓
      tests_collected✓ no_new_failures✓ meaningful_change✓
      independent_verification✗（旧报告无隐藏测试集；本轮 benchmark 已补独立评测器）
结果：after collected=2, passed=2, failed=0, fixed=1, new=0
```

### CLI（2026-12-02）
```
devguard --version / init / doctor / repo import / repo index 全部真实执行通过
```

## 未执行 / 阻塞
- 真实 LLM 模型测试：无 API Key（明确标注 mock 模式）。
- 真实语义 Embedding 实验：无模型/API。
- 真实模型对照与消融：预算/配置阻塞。
- SWE-bench 扩展：扩展任务，未开始。
- Playwright 浏览器截图：本轮完成代码层 SSE 验证，未生成新截图（沿用已有 3 张并标注）。
