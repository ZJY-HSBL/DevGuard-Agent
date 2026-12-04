<div align="center">

<img src="media/hero.svg" alt="reforge. — Repair with evidence. Verify with tests." width="100%">

[English](README.md) · [中文](README_zh.md) · [Architecture](docs/ARCHITECTURE.md) · [Development](docs/development/STATUS.md)

</div>

# Reforge

面向软件缺陷修复的证据驱动智能体工作台（原 DevGuard-Agent），基于 LangGraph、FastAPI 与 Vue，将仓库分析、代码检索、隔离测试、候选补丁和人工审查连接为完整工程流程。

> **开发预览 · 框架优先。** 当前采用明确标记的 Scripted Provider 与预定义修复补丁；测试与验证真实执行。暂不接入真实 LLM 和语义 Embedding，不宣称真实模型修复成功率或正式发布。

## 核心能力

| 模块 | 实现 |
| --- | --- |
| Agent 编排 | LangGraph 条件路由、结构化工具、执行预算、持久化检查点 |
| 代码智能 | AST 解析、BM25、FAISS/RRF 框架及可追溯源码引用 |
| 修复验证 | 严格 Diff 校验、Docker 隔离测试、回归检查、回滚与人工审批 |
| 任务工作台 | 任务入口、实际执行路径、源码证据、测试记录、补丁审查、历史任务 |
| 执行观测 | SSE 持久化事件、结构化日志、受控任务恢复 |
| 算法评测 | Docker 独立评测器、两个缺陷样例、Baseline 适配框架 |

## 工作台

选择仓库并提交任务，跟踪真实执行记录，查看源码、测试及补丁证据。执行路径由真实节点完成事件组成，并非完整的 LangGraph 拓扑图。

[浏览器验收及真实运行截图产物](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47339327676) · [任务驱动设计说明](docs/design/TASK_FIRST.md)

旧版设计预览属于历史资料，不代表当前 UI 的实际运行截图。

## 系统架构

```mermaid
flowchart TD
  U[任务工作台 / CLI] --> A[FastAPI 服务]
  A --> G[LangGraph 状态机]
  G --> P[模型 Provider 接口]
  G --> R[AST 与代码检索]
  G --> T[工具注册与校验]
  T --> S[Docker 沙箱与 Pytest]
  S --> V[补丁及回归验证]
  V --> H[人工审查]
  V -->|失败与回滚| G
  G --> D[(SQLite 检查点和事件)]
  D --> U
```

## 快速开始

需要 Python 3.11–3.12、Node.js 22、Git；执行目标代码需要 Docker。为保持现有环境兼容，GitHub 仓库地址和 `devguard` CLI 命令暂时不变。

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

另开终端，在仓库根目录执行：

```bash
cd frontend
npm ci
npm run dev
```

访问 http://127.0.0.1:5173，在项目页面导入修复演示，再从首页选择该仓库并填入演示目标。查看真实执行事件、测试及候选 Diff；审批不会直接修改原始仓库。Windows 与 CLI 说明见[部署文档](docs/DEPLOYMENT.md)及[演示说明](docs/development/MOCK_REPAIR_STAGE.md)。

## 工程验证

| 检查 | 已记录结果 |
| --- | --- |
| 后端 | 103 项通过、2 项跳过，覆盖率 73% |
| 前端 | 9 项测试通过，类型检查与生产构建通过 |
| 浏览器 | 实际本地 API 联调验收通过 |
| Docker | 此前框架提交 e2398c0 的 10 项集成测试通过 |

[质量检查 CI](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47339327621) · [浏览器 CI](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47339327676) · [Docker CI](https://github.com/ZJY-HSBL/DevGuard-Agent/actions/runs/47333312963)

上述结果是工程测试而非真实模型实验。目前评测样本规模较小，Baseline 仍为脚本或规则实现；Docker 也不是绝对安全边界。

## 文档

- [架构](docs/ARCHITECTURE.md) · [Agent 设计](docs/AGENT_DESIGN.md) · [算法](docs/ALGORITHMS.md)
- [评测](docs/EVALUATION.md) · [部署](docs/DEPLOYMENT.md) · [面试指南](docs/INTERVIEW_GUIDE.md)
- [状态](docs/development/STATUS.md) · [测试报告](docs/development/TEST_REPORT.md) · [决策](docs/development/DECISIONS.md) · [路线图](docs/development/ROADMAP.md) · [交接](docs/development/HANDOVER.md)
- [SVG 标志](media/logo.svg) · [SVG 首页横幅](media/hero.svg) · [品牌开发记录](docs/design/BRAND.md)

## 协议

项目代码采用 MIT；第三方依赖与数据保留各自许可证。
