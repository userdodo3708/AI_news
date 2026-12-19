# Agent 开发规范

> 适用于 `backend/app/agents/`、`backend/app/runtime/`、`backend/app/graph/`、`backend/app/prompts/` 的任何改动。

## 1. 必须遵守的边界

1. **不重复管理状态**：节点间状态、并行、人工中断、检查点只在 `app/graph/`（LangGraph）。Agent 的 `run(ctx, action, **_)` 只处理单节点任务。
2. **统一数据层**：通过 `ctx.db` 与 `app/db/models.py` 读写；不绕过 ORM 直接写表结构，不在 Agent 中维护内存全局表。
3. **证据优先**：任何对模型输出的采信都要校验：
   - 要点/解读证据必须是原文可定位子串；
   - 趋势解读必须引用 `[article_id]` 且 evidence 非空；
   - 知识条目必须有 `knowledge_citations`；
   - 报告引用编号与 `report_citations` 一致。
4. **模型输出不可信**：JSON 解析失败走一次纠正或明确失败；工具调用必须过 `ToolRegistry` 白名单；不得直接执行模型给出的任意工具名/路径。
5. **预算与步数**：使用 `ctx.token_budget` / `ctx.max_steps`；需要 Loop 时使用 `AgentLoop`，不自己写无限循环；对 LLM 调用记录 tokens 与 `cost_usd`（由 `LLMResponse` 提供，`record_step` 累加到 `agent_runs.cost_usd`）。
6. **待证实规则**：仅 T3/T4 来源事件 `unverified`；不得把 `unverified` 内容写成事实类知识或报告「重点关注」。
7. **版本化**：提示词带版本，模型版本写入 `articles.model_version/prompt_version`；换模型/提示词必须跑评估回归并记录对比结果。
8. **轨迹埋点**：新增/调整关键节点埋点，先在 [observability-trace-points.md](../architecture/module-design/observability-trace-points.md) 列出位置与字段，人工审核通过后再并入规范与代码（NFR-OBS-02）。

## 2. 新增一个 Agent 的步骤

1. 在 `docs/requirements/features/` 明确输入、输出、工具、终止条件与证据要求；写 `docs/changes/` 设计与 `/changes/active/` 记录。
2. 在 `backend/app/agents/schemas.py` 扩展 `AgentName`（如需要）。
3. 实现 `app/agents/<name>.py`：
   ```python
   class XxxAgent:
       def __init__(self, *, settings: Settings | None = None, llm: LLMClient | None = None) -> None: ...
       def run(self, ctx: AgentContext, action: str = "...", **params: Any) -> dict[str, Any]: ...
   ```
   - 使用 `AgentContext`；通过 `record_step` 记录关键步骤；通过 `get_tracer()/trace_scope` 写 Langfuse。
   - 返回结构化 dict 并写清计数/失败明细，便于编排汇总。
4. 在 `app/agents/registry.py` 的 `default_agent_registry()` 注册。
5. 在 `app/agents/orchestrator.py` 增加意图/模板节点（模板优先，避免纯 LLM 规划不确定性）；确保 `Plan` DAG 校验通过。
6. 如需 Loop 工具：在 `runtime/tools.py` 注册，声明最小 `allowed_agents`；写工具不自动重试并保证幂等。
7. 在 `app/prompts/` 添加版本化提示词（如 `<agent>.<task>.v1`）。
8. 补测试：单元（解析/校验/降级）+ 集成（DB 读写/幂等）+ 必要时评估；更新 `docs/architecture/module-design/` 对应文档。

## 3. 现有 Agent 速查

| Agent | 文件 | 主要 action | 关键约束 |
|---|---|---|---|
| Orchestrator | `agents/orchestrator.py` | plan（模板/LLM） | DAG 校验、防环、只读工具、默认 6 步 |
| Collector | `agents/collector.py` | collect | 不调用 LLM；robots/限速；失败停用 |
| Analyst | `agents/analyst.py` | analyze_batch | 粗筛→深度分析→证据校验→评分→向量→L4→实体 |
| Knowledge | `agents/knowledge.py` | ingest / reconcile / discover_topics | 事件归并、四状态、强制引用、待证实 |
| Trend | `agents/trend.py` | compute_metrics / detect_signals / capture_signals / weekly_trends | heat_v1 版本落库、evidence 非空 |
| Report | `agents/report.py` | daily_report / weekly_report / interpret_article / qa | `[n]` 引用、模板降级、待证实规则 |
| Reviewer | `agents/reviewer.py` | review（citation/dedup/fact） | 只写 `reviews`，不改报告正文 |

## 4. 提示词与评测联动

- 分类/摘要/实体/解读等模型输出变更，必须覆盖对应评估任务：`summary`、`classification`、`entity_extraction`、`dedup`、`importance_rank`、`qa`。
- `eval_regression.py --compare --fail-on-regression --max-regression 0.05` 为 CI 门禁口径；回退超过阈值应阻止发布。
- 降级路径必须有测试：模型不可用/两次校验失败/JSON 非法时返回模板或明确错误，不能静默产出无证据内容。

## 5. 失败与终止语义

统一使用 `app/runtime/errors.py`：

- `BudgetExceeded`、`MaxStepsExceeded`、`ToolPermissionError`、`ToolNotFoundError`、`AgentOutputError`、`AgentNotImplementedError`、`PlanError`。
- Agent 内部可捕获并降级（如模板解读、关键词检索降级），但必须在返回中明确标记降级原因（如 `generation_method=template`、`vector_ok=false`）。
- 不可恢复错误应向上抛出，由 Graph/Worker 记录到 `agent_runs.errors` 并触发告警，不吞掉。
