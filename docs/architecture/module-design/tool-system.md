# 模块设计：工具系统（Tool System）

> 代码：`backend/app/runtime/tools.py`；MCP 对外工具见 [mcp.md](mcp.md)。

## 1. 设计目标

- 每个工具声明 **允许调用的 Agent 白名单**（`allowed_agents`），Runtime 不信任模型输出的工具名。
- 区分 **只读工具** 与 **写工具**（`write=True`）：只读工具可自动重试（默认最多 2 次），写工具不自动重试，由幂等或人工重跑保证一致性。
- 工具 schema 直接转换为 OpenAI function calling 格式供模型使用。

## 2. 数据结构

```python
@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict          # JSON Schema
    handler: Callable[..., Any]
    allowed_agents: frozenset[str]
    write: bool = False
```

`ToolRegistry`：

| 方法 | 行为 |
|---|---|
| `register(name, description, parameters, handler, allowed_agents, write=False)` | 重名报错 |
| `get(name, agent_name)` | 未注册 → `ToolNotFoundError`；不在白名单 → `ToolPermissionError` |
| `names(agent_name)` / `openai_schemas(agent_name)` | 仅返回该 Agent 可见的工具 |

## 3. 当前内置工具

| 工具 | 允许 Agent | 读写 | 说明 |
|---|---|---|---|
| `get_sources(tier?)` | orchestrator | 只读 | 查询启用中的信源（id、seed_key、等级、抓取方式、频率） |
| `get_recent_stats(days=7)` | orchestrator | 只读 | 最近 N 天 `raw_documents` / `articles` / `crawl_runs` 数量 |

说明：专业 Agent（Collector/Analyst/Knowledge/Trend/Report/Reviewer）以确定性服务调用与结构化 LLM 输出为主，尚未暴露更多 Loop 工具；对外只读能力通过 MCP Server 提供。

## 4. 工具调用记录

每次调用由 `AgentLoop._execute_tool` 执行并记录到 `agent_steps`：`agent_name`、`tool_name`、`tool_input`、`tool_output`（`safe_json` 截断到 8000 字符）、`tokens_in/out`、`latency_ms`、`status`、`error`。LLM 成本由 `recorder.record_step` 累加到 `agent_runs.cost_usd`（`agent_steps` 表本身不存 `cost_usd`）。同时创建 Langfuse span（`{agent}.tool.{name}` 风格，见 [observability-trace-points.md](observability-trace-points.md)）。

## 5. 扩展规范

1. 新工具必须在 `ToolSpec` 中显式声明最小 `allowed_agents`；默认不含写能力。
2. 写工具必须：
   - 通过幂等键或唯一约束防重复；
   - 不自动重试；
   - 输入输出不包含密钥或完整正文（仅 `article_id` / 摘要 / 必要字段）。
3. 工具 handler 接收 `AgentContext`，数据库会话来自 `ctx.db`；不得自行创建全局连接。
4. 为工具权限与重试语义补单测（参考 `test_runtime_loop.py`）。
5. 新增/变更关键埋点需先列入轨迹清单并人工审核（NFR-OBS-02）。
