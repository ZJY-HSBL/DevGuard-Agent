# DevGuard-Agent 算法评测体系

> 面向 Agent 算法工程师面试的可独立运行评测框架。**当前为 stub（规则基线）模式**：
> 所有 Baseline 使用确定性规则生成候选补丁与定位，用于验证评测器、指标、消融与
> 实验流水线的正确性。**这些结果不是真实大模型的修复成功率**，真实模型实验需要
> 用户配置 API Key 与调用预算（见下）。

## 设计原则

1. **独立评测器**：`evaluators/repair.py` 共享严格 Diff 校验器及 Docker 测试执行器，在独立临时目录
   应用受限补丁，并在容器内执行**隐藏测试与回归测试**。无 Docker 时不执行候选代码。gold patch 与 hidden tests 只存在于 `datasets/manifests/`，
   Baseline 与 Agent 只能看到 `VisibleTask`。
2. **统一协议**：所有方法共享同一数据集、代码版本、可访问范围、评测器与预算口径。
3. **诚实标注**：区分 `independently_verified` / `verified_on_available_tests` /
   `verification_failed` / `insufficient_evidence`；不删除对 DevGuard 不利的样本。
4. **运行时隔离 ≠ 训练数据污染免疫**：公开示例可能已进入模型训练数据，报告须明确此风险。

## 目录

```
benchmarks/
├── datasets/
│   ├── dev/            # 可见任务（Agent/Baseline 可读）
│   ├── test/           # 独立测试集（当前为空，待扩充）
│   └── manifests/      # 评测器专用：gold patch / hidden tests / 缺陷位置
├── baselines/          # direct_llm / react / plan_execute / react_rag / ours
├── evaluators/         # repair.py（独立验证）+ metrics.py（指标聚合）
├── runners/runner.py   # 编排 + 原始结果落盘
├── results/<run-id>/   # config.json / summary.json / per_task_results.jsonl /
│                       # metrics.csv / failures.csv / execution_traces.jsonl
└── reports/            # 实验报告（待真实模型实验后生成）
```

## CLI

```bash
cd backend
.venv/bin/python -m app.cli.main benchmark validate-dataset --split dev
.venv/bin/python -m app.cli.main benchmark run --suite smoke --run-id smoke-001
.venv/bin/python -m app.cli.main benchmark run --run-id full-001
.venv/bin/python -m app.cli.main benchmark report full-001
```

## 指标

- 缺陷修复成功率（独立评测通过 / 纳入统计任务）
- Top-1 / Top-3 / Top-5 定位准确率（符号级，文件级不算精确命中）
- MRR = (1/N) Σ 1/rank_i，未命中记 0
- 回归失败率、平均工具调用 / 模型调用 / Token / 执行时间 / 补丁尝试次数

历史 stub 结果示例（full-003，2 个计算器任务；来自旧宿主机评测器，非新版 Docker 结果）：

| 方法 | 修复成功率 | Top-1 | MRR | 说明 |
|---|---|---|---|---|
| direct_llm / react / plan_execute / react_rag | 1.0 | 0.0 | 0.0 | 文件级定位，非符号级 |
| ours | 1.0 | 1.0 | 1.0 | 证据驱动定位到符号 |

> 注意：修复成功率均为 1.0 是因为规则基线直接产出 gold patch，**仅反映旧版流程的行为**，不代表任何方法的真实能力差异。定位指标差异反映符号级粒度设计。

## 消融实验

`baselines/strategies.py` 的 `make_result()` 通过 `use_evidence` / `use_retrieval` /
`use_patch` 开关控制组件参与，可作为消融变量（w/o EFL、w/o Hybrid、w/o Routing 等）
的代码基础。真实消融需在各组件真正参与 Agent 执行后，用真实模型重跑。

## 扩展到真实模型

1. 在 `benchmarks/configs/` 增加实验配置（模型、预算、数据集版本）。
2. 将 `Baseline.solve()` 中的规则桩替换为 `app.providers` 的真实 LLM 调用 +
   DevGuard 工具链；Baseline 仍不得读取 `EvalManifest`。
3. 设置最大模型调用次数 / Token / 费用 / 补丁尝试 / 执行时间预算；预算不足时停止并保存已有结果。
4. 真实结果写入 `results/<run-id>/`，与 stub 结果分离标注。
5. 扩充 `datasets/test/` 至 20+ 独立缺陷任务，按项目或缺陷模板隔离 dev/test。

## 验证命令

```bash
cd backend
.venv/bin/python -m pytest tests/test_benchmarks.py -q   # 结构测试；Docker 集成需 DEVGUARD_RUN_DOCKER_DEMO=1
```
