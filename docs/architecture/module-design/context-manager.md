# 模块设计：上下文管理器（Context Manager）

> 代码：`backend/app/runtime/context.py`、`backend/app/runtime/loop.py`（`estimate_tokens`、`_group_units`、`compress_messages`）。

## 1. AgentContext

```python
@dataclass
class AgentContext:
    agent_name: str
    goal: str
    run_id: int | None = None
    node_id: str = ""
    token_budget: int = 60_000
    max_steps: int = 12
    params: dict[str, Any] = field(default_factory=dict)
    upstream: dict[str, Any] = field(default_factory=dict)
    db: Session | None = None
    step_no: int = 0
    tokens_used: int = 0
    cost_usd: float = 0.0
```

- 每次调用由 LangGraph 的 execute 节点构造并传给 Agent；`token_budget` / `max_steps` 由任务级预算下发，Runtime 强制执行；`step_no` / `tokens_used` / `cost_usd` 在 Runtime 内累计（有 `run_id` 时同时落库 `agent_steps` / `agent_runs`）。
- `upstream` 传递上游节点输出；上下文对象携带数据库会话与 run 信息，供 `recorder.record_step` 写审计与 Langfuse 关联。

## 2. Token 估算

`estimate_tokens(messages)`：内容字符数（JSON 序列化后）+ tool_calls 字符 + 每条消息 8 字符，按 **约 4 字符/token** 粗估，至少 1。用于预算与压缩触发判断，不替代 LLM 返回的真实 usage。

## 3. 压缩策略（`compress_messages`）

触发条件：`estimate_tokens(messages) > token_budget × 0.7`（`context_trigger_ratio=0.7`）。

步骤：

1. 保留所有 `system` 消息。
2. 截断过长工具结果：单条 `role=tool` 内容超过 1200 字符截断并标记 `…[已截断]`。
3. 将非 system 消息按「assistant(tool_calls) + 其后所有 tool 结果」成组（`_group_units`），保证压缩后 tool_call 协议仍合法。
4. 若组数 ≤ 3（`keep_recent_units=3`），仅做截断并返回。
5. 否则：
   - 最早的用户目标截取前 500 字符作为 `goal_hint`；
   - 被丢弃的较早组（最多最近 20 组）中的工具结果各取 160 字符，汇总为「关键工具结果摘要」；
   - 生成一条 `user` 消息：`【上下文压缩】更早的 N 组消息已折叠…`（总长 ≤ 1800 字符）；
   - 拼接为 `system + 压缩摘要 + 最近 3 组完整消息`。

发生压缩时 Loop 写一条 `status=skipped` 的 `agent_steps` 记录（`note=context_compressed`），便于事后审计。

## 4. 约束与改进方向

- 当前压缩摘要是抽取式折叠，不是小模型生成摘要；不得在其中加入原文未出现的事实。
- 压缩不得删除 system 提示词与当前节点目标，不得拆散 tool_call/tool_result 配对。
- 未来若引入 LLM 摘要压缩，必须先在 `docs/architecture/module-design/observability-trace-points.md` 中登记新的埋点并人工审核（NFR-OBS-02）。
- 单篇预算目前不是硬中断（async 任务内单次 LLM 调用可略超），预算与成本口径详见 [backlog](../../../plans/backlog.md) NFR-COST-04。
