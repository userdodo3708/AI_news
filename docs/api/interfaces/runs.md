# API：任务与 Agent 运行追踪

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| POST | `/api/v1/runs` | editor+ | 创建任务并入队（201） |
| GET | `/api/v1/runs` | 公开读 | 任务列表（`limit`、`offset`、`status`） |
| GET | `/api/v1/runs/{run_id}` | 公开读 | 任务详情（plan、状态、token、cost、checkpoint、errors） |
| GET | `/api/v1/runs/{run_id}/steps` | 公开读 | `agent_steps` 列表（工具调用、输入输出、耗时、tokens） |
| POST | `/api/v1/runs/{run_id}/cancel` | editor+ | 取消任务 |
| POST | `/api/v1/runs/{run_id}/resume` | editor+ | 恢复等待审核/失败的任务（202） |
| GET | `/api/v1/runs/{run_id}/stream` | 公开读 | SSE 推送 step / status 事件 |

## POST /api/v1/runs

```json
{
  "goal": "抓取过去 7 天 AI Agent 方向的重要资讯，整理入库，分析本周趋势，并生成周报",
  "trigger_type": "user",
  "token_budget": 200000,
  "max_steps": 120
}
```

- `goal` 1~2000 字符；`trigger_type ∈ user|schedule|subscription`；`token_budget` 1000~2,000,000；`max_steps` 1~1000。
- 响应 201：run 字典（`id`、`status`、`intent`、`plan`、`token_budget`、`max_steps`、`tokens_used`、`cost_usd`、`checkpoint`、`enqueued` 等）。
- 意图示例：`抓取 simonwillison 最新资讯，最多 2 条`（collect）、`分析待处理资讯，最多 3 条`（analyze）、`生成周报`（report / composite）。

## POST /api/v1/runs/{run_id}/resume

```json
{"decision": "approve"}
```

`decision ∈ approve|reject`。用于 `waiting_review`（人工审核中断）或失败后的恢复。

## 状态机

`queued → running → succeeded | waiting_review → running → succeeded | failed | cancelled`

注意：失败节点当前按新线程重跑（跨进程 resume 联调为遗留项，TD-D06）。
