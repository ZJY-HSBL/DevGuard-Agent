# DevGuard-Agent

[English](README.md) · [中文](README_zh.md)

**基于 LangGraph 的自主软件测试与缺陷修复智能体系统**

DevGuard-Agent 是一个工程级智能体系统：导入 Python 项目，分析代码结构，检索相关证据，在 Docker 沙箱中执行真实测试，定位缺陷，生成候选补丁，并通过回归约束验证修复。它面向 Agent 算法研究、GitHub 开源展示与技术面试，而非聊天机器人或固定工作流。

> **状态（v0.4.0 基线，尚未发布 Release）：** 后端 + LangGraph 引擎 + 代码 RAG + 修复引擎已实现并验证；Web 工作台（Phase 6）与评测体系（Phase 7）进行中。无 LLM API Key 时系统以明确标注的 **mock 模式**运行，绝不将模拟结果冒充真实模型实验。

## 核心能力

- **真实 LangGraph 状态图** — 17 个节点 + 条件路由；LLM 从经过校验的候选工具集中选择下一步行动。预算、验证、审批等安全门是确定性程序规则。
- **代码智能** — 不 import 不可信代码即可完成 AST 结构解析；按函数/类/模块语义分块；混合检索（BM25 + FAISS + RRF），返回真实路径/符号/行号；Embedding 不可用时显式降级为关键词检索。
- **工具注册表** — 结构化参数校验、权限级别、超时、副作用标识、审批要求、成本统计；工具均有真实实现，结果可追溯至文件、命令与测试记录。
- **隔离执行** — pytest 在非 root、无网络、只读挂载、资源受限的容器中运行；沙箱不可用绝不降级到宿主机。
- **回归约束修复** — 补丁经过格式/路径/语法校验，应用到隔离工作区，重新测试，检查新增失败，失败则回滚；10 项验收检查；绝不凭 LLM 判断认定修复成功。
- **状态持久化与审批** — 任务/线程状态快照、暂停/恢复、审批绑定补丁哈希、任务工作区隔离。
- **Web API + CLI** — FastAPI 提供仓库/任务/补丁/报告 REST 接口；CLI 与 Web 共享同一 services 层，无重复实现。

## 系统架构

```
用户（Web / CLI）
      ↓
API 层（FastAPI + REST）── services（仓库 / 任务 / 检索）
      ↓
Agent 决策层（LangGraph 图 + 条件路由 + checkpoint）
      ↓
代码分析（AST）+ 混合检索（BM25/FAISS/RRF）+ 工具注册表
      ↓
工具执行（读/搜/测/应用/回滚）+ LLM Provider 抽象层
      ↓
Docker 沙箱（非 root、无网络、只读、资源限制）
      ↓
SQLite（仓库、任务、事件、检查点、测试、补丁、记忆、评测）
```

## 无模型修复演示（v0.6-dev 开发版）

参见[本轮开发记录及运行步骤](docs/development/MOCK_REPAIR_STAGE.md)。内置修复示例使用明确标记的预定义补丁，而非真实 LLM 生成结果；基准和回归测试仍必须在 Docker 中真实执行。当前开发版尚待完整 CI 与浏览器联调。

## 快速开始

完整说明见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。

```bash
git clone https://github.com/ZJY-HSBL/DevGuard-Agent.git
cd DevGuard-Agent/backend
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# 构建隔离测试运行时镜像
docker pull python:3.11-slim
docker build -f ../docker/Dockerfile.test -t devguard-test-runtime:0.1.0 ..

.venv/bin/devguard init
.venv/bin/devguard doctor
.venv/bin/devguard repo import ../examples/buggy_projects/calculator --name calc
.venv/bin/devguard task run <repository-id> --goal "检查边界条件缺陷"
```

启动 API：

```bash
.venv/bin/uvicorn app.main:app --port 8000
# GET http://localhost:8000/api/v1/health
# GET http://localhost:8000/openapi.json
```

运行测试：

```bash
cd backend && .venv/bin/python -m pytest tests/ -q
# 37 passed（v0.4.0 基线）
```

## 新版界面设计预览

![新版工作台布局](docs/design/workspace-preview.png)

[独立 HTML 预览](docs/design/workspace-preview.html) · [阶段说明与验证限制](docs/development/UI_WORKSPACE_STAGE.md)

预览使用实际项目 CSS 和明确标注的示例事件，并非新版本实际前后端运行截图。旧版真实截图仍保留在 `docs/screenshots/`。本阶段不调用真实 LLM；全量构建、CI 与端到端联调待验证。


## 文档

- [架构](docs/ARCHITECTURE.md) · [Agent 设计](docs/AGENT_DESIGN.md) · [算法](docs/ALGORITHMS.md)
- [评测](docs/EVALUATION.md) · [部署](docs/DEPLOYMENT.md) · [面试指南](docs/INTERVIEW_GUIDE.md)
- [状态](docs/development/STATUS.md) · [测试报告](docs/development/TEST_REPORT.md) · [决策](docs/development/DECISIONS.md) · [路线图](docs/development/ROADMAP.md) · [交接](docs/development/HANDOVER.md)

## 协议

项目代码采用 MIT；第三方依赖与数据保留各自许可证。
