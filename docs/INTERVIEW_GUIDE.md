# 面试指南（要点，关联真实代码）

每个答案须关联实际代码/模块/实验结果，不编造能力。

## 什么是 Agent？
能感知环境、决策并采取行动以达成目标的系统。本项目中 = LLM 决策 + LangGraph 状态编排 + 工具 + 记忆，见 `app/agent/`。

## 为什么用 LangGraph？
需要显式状态、条件路由、可中断/恢复、检查点。`app/agent/graph/builder.py` 用真实 StateGraph + 条件边，非固定流程。

## ReAct 如何实现？
`select_action` 由 Provider 输出结构化决策（action/tool_name/arguments），`execute_tool` 执行，`observe_result` 反馈，构成推理-行动-观察循环。

## Agent 如何选择工具？
`ToolRegistry.candidates_for()` 按权限上限过滤，`select_action` 仅在候选集内选择；参数经 Pydantic 校验，见 `app/tools/`。

## 状态如何持久化？
LangGraph checkpoint；`AgentService.snapshot()/resume()`；应用层 `agent_checkpoints` 表。详见 AGENT_DESIGN.md 与 DECISIONS D2。

## 代码 RAG 如何实现 / 为什么 AST 分块 / 混合检索如何融合？
见 `app/retrieval/` 与 ALGORITHMS 算法一。AST 分块保持函数/类语义；BM25+FAISS 用 RRF 融合。

## 如何定位软件缺陷 / 避免幻觉？
证据驱动评分；所有引用来自真实 AST/检索/测试记录；源码引用含真实路径/符号/行号/commit。

## 如何测试生成 / 验证补丁 / 避免改测试掩盖缺陷？
见 `app/repair/`。回归约束验证检查未删测试、未弱化断言；原始/生成/独立测试分开管理。

## 如何抑制重复失败 / 处理中断 / 安全隔离？
失败指纹与阈值切换（`failure_fingerprint.py`）；checkpoint 恢复；Docker 非 root/无网络/只读/资源限制。

## 如何开展 Agent 评测 / 为何不直接调 LLM 生成补丁？
见 EVALUATION.md；直接生成补丁缺少证据定位、回归验证与回滚，可靠性不足。

## 项目真实失败案例与局限
- 无 API Key → 全部 mock 决策；local_hash embedding 非语义；无独立隐藏测试集；前端与评测未实现。
- 见 TEST_REPORT.md 与 STATUS.md。

## 哪些操作由确定性程序控制？
预算/超时、路径校验、补丁验证、审批绑定哈希、回滚校验、沙箱约束。

## Coding Agent 承担了什么开发工作？
本仓库由 Coding Agent 在用户指令下创建真实工程文件、安装依赖、构建镜像、运行测试、生成迁移并准备提交；所有结果以仓库代码与测试为准。

## 还有哪些优化方向？
自定义 SQLite checkpointer、真实 Embedding、异步任务队列 + SSE、Web 工作台、评测数据集与消融、安全测试与覆盖率。
