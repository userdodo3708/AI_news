# 模块设计：Agent Loop（Runtime）

> 代码：`backend/app/runtime/{loop.py,context.py,errors.py,recorder.py}`。规范来源：`plans/archive/development-plan-v0.5.md` §6.1.1。

## 1. 职责边界

- **只负责单个节点内**：调 LLM → 解析输出/工具调用 → 执行工具 → 回填观察，直到输出最终结果或触达终止条件。
- **不负责**：节点间跳转、并行扇出、检查点、人工中断（这些属于 `app/graph/` LangGraph）。
- **不信任模型**：工具名/参数走注册表白名单校验；输出 JSON 走解析与一次纠正。

## 2. 执行流程

```text
AgentLoop.run(ctx, system_prompt, messages, expect_json=True, temperature=0, max_tokens=1024)
  loop:
    1. 预算检查：ctx.tokens_used >= ctx.token_budget → record(error, budget_exhausted) + event → BudgetExceeded
    2. 步数检查：local_steps >= ctx.max_steps → record(error, max_steps_exceeded) + event → MaxStepsExceeded
    3. 上下文压缩：compress_messages(...)（超过预算 70% 触发），发生压缩时记 skipped 步骤
    4. 调 LLM：_chat_with_retry（可重试错误指数退避；记录 tokens/latency/cost_usd）
    5. 无 tool_calls：
       - expect_json=False → 记录 text，返回 AgentResult({"text": ...})
       - expect_json=True → extract_json；非法则最多 1 次纠偏提示（JSON_CORRECTION_PROMPT），
         再失败 → AgentOutputError
    6. 有 tool_calls：逐个校验权限（ToolRegistry.get(name, agent_name)）→ 执行（只读工具最多重试 2 次，
       write=True 不重试）→ 写 agent_steps → 观察结果回填 convo，继续循环
```

## 3. 终止条件

| 条件 | 异常/结果 | 记录 |
|---|---|---|
| 输出合法结构化结果 | `AgentResult(output, steps_used, tokens_used, stopped_reason="completed")` | `agent_steps` |
| token 预算耗尽 | `BudgetExceeded` | 步骤 `status=error` + Langfuse event `runtime.budget_exhausted` |
| 超过最大步数 | `MaxStepsExceeded` | 步骤 `status=error` + Langfuse event `runtime.max_steps_exceeded` |
| 连续两次非法 JSON | `AgentOutputError` | 步骤 error |
| 工具权限不足/不存在 | `ToolPermissionError` / `ToolNotFoundError` | 由调用方记录失败 |

默认上限（`app/core/config.py`）：`orchestrator_max_steps=6`、`worker_max_steps=12`、`collector_max_steps=20`、`default_token_budget=60000`。任务级预算与步数写入 `agent_runs.token_budget/max_steps`，可按请求覆盖。

## 4. 上下文与工具

- 上下文压缩见 [context-manager.md](context-manager.md)。
- 工具注册与权限见 [tool-system.md](tool-system.md)。
- 每次 LLM 调用、工具调用、压缩、终止都通过 `recorder.record_step` 落 `agent_steps`（`(run_id, step_no)` 唯一），ID 与 Langfuse metadata 中的 `step_no` 对应。

## 5. 使用方式

- Agent 的 `run(ctx, action, **kwargs)` 内部可组合多次 LLM 调用与确定性逻辑；需要模型自由推理/调用工具时使用 `AgentLoop`。
- Orchestrator 在模板未命中时用 `AgentLoop` + 只读工具（`get_sources`、`get_recent_stats`）生成计划；其余专业 Agent 以确定性流水线 + 结构化 LLM 调用为主，Agent Loop 作为统一运行时基座。
- 新增 Agent 的约束见 [development/agent-development.md](../../development/agent-development.md)。
