# DECISIONS — 技术决策记录

## D1：LangGraph 1.x 的 checkpoint 通道命名
- 决策：状态字段 `checkpoint_id` 改名为 `graph_checkpoint_id`。
- 原因：LangGraph 1.2.24 将 `checkpoint_id` 作为保留通道名，直接用作 State 字段会编译失败。
- 影响：语义不变（仍存 checkpoint 引用），仅字段名调整。
- 恢复条件：若 LangGraph 后续版本放开保留字，可评估改回。

## D2：SQLite checkpointer 由应用 DB 承载
- 决策：当前使用 LangGraph InMemorySaver + 应用 DB 的 `agent_checkpoints` 表持久化摘要。
- 原因：langgraph-checkpoint 4.x 未内置 SQLite saver（`langgraph.checkpoint.sqlite` 不存在）。
- 局限：进程重启后内存 saver 丢失；长期方案应实现自定义 BaseCheckpointSaver 落库。
- 恢复条件：Phase 5 需完整"服务重启恢复"时实现自定义 saver。

## D3：Embedding 降级策略
- 决策：默认 `embedding_enabled=false`，检索降级为 BM25；提供 LocalHashEmbedding 供演示。
- 原因：无真实 Embedding 模型/API Key；local_hash 无语义价值，明确标注 `semantic=False`。
- 影响：不宣称具备真实语义检索。
- 恢复条件：配置真实 embedding provider 后开启。

## D4：Docker 测试镜像预构建
- 决策：构建 `devguard-test-runtime:0.1.0`（锁定 pytest 9.0.1），测试时仅挂载目标仓库。
- 原因：依赖获取与测试执行分离；不得执行目标仓库任意安装命令。
- 影响：目标项目需能在此镜像环境运行 pytest。
- 恢复条件：支持多语言/多版本时扩展镜像矩阵。

## D5：Agent 任务同步执行（当前）
- 决策：tasks API 内联运行 Agent，而非后台 worker。
- 原因：保证 demo 可复现、无外部队列依赖。
- 局限：单任务阻塞请求；生产需异步化。
- 恢复条件：Phase 6 引入任务队列/SSE 时改造。

## D6：前端目录结构
- 决策：规划 Vue3 + TS + Element Plus + Pinia + Monaco + Vite（未实现）。
- 原因：见技术栈规格；尚未进入 Phase 6。
