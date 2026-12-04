# ROADMAP — 开发路线图

> 2026-12-04 update: remote base snapshot `268a756` was uploaded successfully; historical references below to remote `9094e92` are superseded. New workspace stage source changes are documented in [UI_WORKSPACE_STAGE.md](UI_WORKSPACE_STAGE.md). Ten UI routes implemented; full build/CI/E2E pending. Real models intentionally deferred. Older test results below are historical.


| Phase | 目标 | 状态 | 验收 |
|---|---|---|---|
| 0 | 仓库检查与初始化 | ✅ 完成 | 确认仓库/权限/环境/依赖版本 |
| 1 | 最小可运行工程 | ✅ 完成 | 导入示例项目并真实执行测试 |
| 2 | LangGraph 最小 Agent 闭环 | ✅ 完成 | mock 下依据工具结果动态决策 |
| 3 | 代码 RAG | ✅ 完成 | 检索真实源码位置与证据 |
| 4 | 自主测试与修复 | ✅ 核心完成 | 真实缺陷修复闭环（已验证） |
| 5 | Agent 策略优化 | 🟡 部分完成 | 失败恢复/暂停继续/审批拒绝演示 |
| 6 | Web 全栈工作台 | 🟡 部分完成 | 核心 3 页已实现并构建/测试通过；SSE 与其余页面待补 |
| 7 | 算法评测 | ⬜ 未开始 | 可追溯、可复现、公平比较 |
| 8 | 安全与质量优化 | ⬜ 部分 | 单元/集成/安全测试、覆盖率 |
| 9 | GitHub 正式交付 | ⬜ 未开始 | 双语 README、文档、Release |

## 依赖关系
- Phase 6 依赖 Phase 1-4 的 services 层（已完成）。
- Phase 7 依赖 Phase 4 修复引擎与独立评测器（评测器待建）。
- Phase 8 贯穿各阶段。

## 版本路线（尚未发布）
v0.1.0 基础工程与隔离执行 → v0.2.0 LangGraph 引擎 → v0.3.0 RAG 与缺陷定位 →
v0.4.0 测试生成与修复 → v0.5.0 状态恢复与审批 → v0.6.0 Web → v0.7.0 评测 →
v0.8.0 性能安全 → v1.0.0 验收交付。
