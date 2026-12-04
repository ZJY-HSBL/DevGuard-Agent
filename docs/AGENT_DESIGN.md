# Agent 设计

## 状态（AgentState）

包含 task_id / thread_id / repository_id / base_commit / user_goal / messages / task_plan /
current_step / repository_summary / retrieved_context / candidate_locations / tool_calls /
tool_results / baseline_tests / generated_tests / failure_signatures / current_patch /
patch_history / verification_results / retry_count / step_count / token_usage /
execution_budget / approval_status / graph_checkpoint_id / error_info / task_status / final_report。

> `graph_checkpoint_id` 承载设计中的 checkpoint_id 语义；LangGraph 1.x 将 checkpoint_id 作为保留通道名。

大内容（完整源码/日志）存文件或 DB，状态中只保留引用、摘要与哈希。

## 节点（17 个）

initialize_task → inspect_repository → understand_goal → plan_task → select_action →
retrieve_context / execute_tool → observe_result → localize_fault → generate_test /
generate_patch → verify_patch → recover_from_failure → replan_task → human_review → finalize_task。

## 条件路由

`app/agent/router.py` 提供确定性路由：初始化/检查/计划后路由、动作分发、观察后路由、
定位后路由、验证门（通过→审批，失败→恢复）、恢复后路由、审批后路由。

**安全门不可被 LLM 覆盖**：预算超限、验证未通过、审批拒绝均由程序规则裁决。

## 状态持久化与恢复

- LangGraph `InMemorySaver` 提供线程内 checkpoint；`AgentService.snapshot()` 可查询状态。
- `AgentService.run(resume=True)` 从 checkpoint 恢复，不重复执行副作用。
- 应用层 `agent_checkpoints` 表记录摘要（长期方案见 DECISIONS D2）。

## 执行预算（默认）

最大决策步数 40、工具调用 60、补丁尝试 5、同类失败重复 2、单次工具超时 120s、
单任务总时长 15 分钟、Token 预算可配置。超限正常终止并输出已有证据。
