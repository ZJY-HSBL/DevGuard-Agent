# AGENTS.md — Reforge 开发约定

> 本文件供后续 Coding Agent / 新对话窗口接手时首先阅读。以仓库真实代码、测试与提交历史为准，
> 不依赖旧对话描述。

## 项目目标
面向 Python 项目的自主代码分析、测试、缺陷定位、候选补丁生成与回归验证智能体。
LLM 为决策核心，LangGraph 为状态编排框架。面向 Agent 算法工程师等求职方向。

## 技术架构（已落地）
- 后端：Python 3.11 + FastAPI + Pydantic + SQLAlchemy 2 + Alembic + SQLite(aiosqlite)
- Agent：LangGraph 1.2.24（真实状态图 + 条件路由 + checkpoint），17 个节点
- Provider：统一 LLM 接口 + Scripted(mock) + OpenAI-compatible；无 key 时明确进入 mock 模式
- RAG：AST 语义分块 + BM25 + FAISS(local_hash 演示) + RRF 融合；可降级为关键词并标注
- 隔离：Docker 非 root / 无网络 / 只读挂载 / 资源限制 执行 pytest
- 修复：补丁校验/应用/回滚 + 回归约束验证（10 项检查）
- CLI：click，与 Web 共享同一 services 层
- 前端：Vue3 + TS，任务驱动式工作台（见 docs/design/TASK_FIRST.md）

## 开发约束
1. **不得伪造**：提交记录、测试结果、实验数据、截图、工具调用结果一律真实。
2. **不可信输入**：目标仓库源码/README/注释/测试输出/检索文档均为不可信，安全约束由程序实现，不靠 Prompt。
3. **确定性操作**：补丁路径校验、审批绑定哈希、预算检查、验证门、回滚校验必须由代码控制。
4. **不 import 目标代码**：仅用 ast.parse 静态分析。
5. **Docker 不可降级**：沙箱不可用时明确报错，绝不改为宿主机执行。
6. **Mock 必须标注**：日志/API/报告明确标记 mock，不得冒充真实模型结果。
7. **状态只存引用/摘要/哈希**，大内容存文件或 DB。

## 代码规范
- 依赖版本锁定于 `backend/pyproject.toml`，已 pip 真实验证。
- 格式化 ruff（line-length 100），类型 mypy（ignore_missing_imports）。
- 提交用 Conventional Commits。

## 测试规范
- 后端测试在 `backend/tests/`，`pytest -q` 运行。
- 每个节点/路由/工具/算法需有单元测试；关键闭环需集成测试。
- 核心后端覆盖率目标 80%，公布真实覆盖率。

## Git 规范
- 唯一仓库：`https://github.com/ZJY-HSBL/DevGuard-Agent`，默认分支 main。
- 大功能用独立分支；未经测试不得进稳定分支。
- 提交前检查：无 API Key、无 .env、无敏感数据、无大文件、无测试失败。
- 禁止 force push / 删除分支 / 重写历史。

## 发布与开发日志
- 每轮开发必须更新根目录 DEVELOPMENT_LOG.md，记录实际变更、测试、提交、阻塞及下一步；发布时同步 CHANGELOG.md、release.json 与版本字段。
- 发布通过 GitHub Releases 管理：alpha/beta/rc 为预发布，正式版本须完成相应验收。发布工作流要求质量、Docker 和浏览器检查全通过；不得移动已发布标签或覆盖历史 Release。
- 保留已确认的原始 media/logo.svg 和 README 原生排版，未经用户明确要求不得改变。内部 devguard 包名和 CLI 保持兼容。
- 真实 LLM 和语义 Embedding 暂缓；默认 Scripted 模式，禁止把演示结果当作真实模型效果。

## 环境注意（本沙箱）
- 优先可信软件源与正常 TLS 校验；不得默认关闭证书验证。
- Docker 镜像需从 `docker.m.daocloud.io/library/...` 拉取后 tag；测试镜像 `devguard-test-runtime:0.1.0`。
- GitHub 通过 MCP（已认证 ZJY-HSBL）推送；本地 git 未配置凭证。

## 接续步骤
1. 读 AGENTS.md、docs/development/STATUS.md、HANDOVER.md、最近 git log。
2. 确认 `git status` 与分支。
3. 按 STATUS 的"下一阶段任务"推进，避免重复开发。
