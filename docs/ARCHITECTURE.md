# 系统架构

采用模块化单体架构，将 Agent 主控服务与不可信目标代码执行环境隔离。分七层：

| 层 | 职责 | 关键模块 |
|---|---|---|
| 用户交互 | Web 工作台（规划）、CLI | `app/cli/main.py` |
| API 服务 | 仓库/任务/补丁/报告 REST + OpenAPI | `app/main.py` |
| Agent 决策 | 任务理解、计划、工具选择、状态转移、恢复、终止 | `app/agent/graph/builder.py`, `router.py` |
| 代码智能 | AST 解析、分块、混合检索、失败排序 | `app/analysis/`, `app/retrieval/` |
| 工具执行 | 读文件、搜索、测试、补丁应用/回滚 | `app/tools/builtin.py`, `app/repair/` |
| 安全隔离 | 容器执行、路径限制、命令约束、权限审查 | `app/core/security.py`, `app/sandbox/` |
| 数据存储 | 仓库/任务/检查点/测试/补丁/记忆/评测 | `app/models/entities.py`, `app/db/` |

## 数据流（一次任务）

1. 导入仓库（固定 commit）→ 写入 `repositories` + `repository_versions`。
2. 创建任务 → LangGraph `initialize_task` → `inspect_repository`（AST）→ `understand_goal` → `plan_task`。
3. 循环：`select_action`（LLM 从候选工具选）→ `execute_tool` → `observe_result` → 条件路由。
4. 证据充分后 `localize_fault` → `generate_patch` → `verify_patch`（确定性门）。
5. 验证通过 → `human_review`（中断）→ 人工审批 → `finalize_task`。
6. 全程事件写入 `task_events`，测试结果写入 `test_runs`/`test_cases`，补丁写入 `patches`/`patch_verifications`。

## 安全边界

- 目标代码从不 import/exec；仅 `ast.parse` 静态分析。
- 所有模型输出不进入宿主机 Shell；测试仅在 Docker 容器执行。
- 补丁路径经规范化与工作区范围检查；审批绑定补丁哈希。
- 状态只存引用/摘要/哈希，大内容存文件或 DB。
