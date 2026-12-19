# 模块设计：Orchestrator 与 LangGraph 编排

> 代码：`backend/app/agents/orchestrator.py`、`orchestrator` 输出 schema 在 `app/agents/schemas.py`；图编排 `app/graph/{builder,state,checkpointer}.py`。

## 1. Orchestrator

### 意图与模板

- `Intent = collect | analyze | knowledge | trend | report | qa | track | composite`（`schemas.py` 中另含 `AgentName = collector|analyst|knowledge|trend|report|reviewer`）。
- 规划优先 **确定性模板**，避免 LLM 不确定性：
  - `collect`：从目标文本提取信源 seed_key 与「最多 N 条」；
  - `analyze`：`analyst.analyze_batch`；
  - `knowledge`、`trend`（支持 `weekly_trends` 等动作参数）、`report`（日报/周报/专题）、`qa`、`track`（订阅匹配/通知）；
  - `composite`：抓取 → 分析 → 知识 →（趋势）→ 报告 → Reviewer，复核任务生成 `waiting_review`。
- 未命中模板时，使用强模型 + 只读工具（`get_sources`、`get_recent_stats`）走 Agent Loop 生成计划。

### 输出 schema

```json
{
  "intent": "composite",
  "plan": {
    "nodes": [
      {"id": "n1", "agent": "collector", "action": "collect", "params": {}, "depends_on": []}
    ]
  },
  "token_budget": 60000,
  "max_steps": 60,
  "requires_human_review": true
}
```

`Plan` 校验：节点 id 唯一、不得依赖自己、依赖必须存在、Kahn 拓扑排序检测环。默认 `token_budget=60000`（1000~2,000,000），`max_steps=60`（1~1000）。

## 2. LangGraph 图

```text
START → plan → execute ──(全部完成)──▶ [human_review?] → finalize → END
                  │                         │
                  └──(还需执行/可重试)──▶ execute
                                            └─ interrupt() 挂起，PostgresSaver 保存检查点
```

| 节点 | 职责 |
|---|---|
| `plan` | 读取/更新 `agent_runs`，调 Orchestrator 生成或读取 plan，写 `token_budget/max_steps/checkpoint`，初始化状态 |
| `execute` | 每轮挑出依赖已满足的节点；无依赖冲突的节点用线程池并行；构造 `AgentContext` → Registry 取 Agent → 执行；记录步骤/错误；取消检查（`RunCancelledError`） |
| `human_review` | `interrupt()` 挂起等待人工决定；`POST /runs/{id}/resume {decision}` 恢复 |
| `finalize` | 汇总状态（`succeeded` / `failed` / `waiting_review` / `cancelled`）、token、成本、checkpoint 摘要、告警 |

## 3. 状态与恢复

- `RadarState` 保存 run_id、goal、plan、node_outputs、status、errors、token 计数等。
- 检查点：`checkpointer_backend` 默认 `postgres`（PostgresSaver，连接串由 `DATABASE_URL` 转换），测试可用 `memory`。
- `agent_runs.checkpoint` 保存状态摘要供 API 查询；失败后重跑按新线程/新 run 处理（TD-D06 跨进程 resume 联调待补）。
- 状态流转只在 LangGraph，Agent Loop 不管理节点跳转（NFR-ARC-02）。

## 4. 人工审核触发

满足任一条件进入 `waiting_review`：计划 `requires_human_review=true`（composite/报告）、Reviewer 返回 `needs_revision`、报告中出现「待证实」事件作为主结论等。`resume` 的 `approve`/`reject` 决定继续或终止。

## 5. 失败重试约定

- LLM 调用：可重试错误指数退避（`llm_max_retries=3`）。
- 工具调用：只读 2 次，写 0 次。
- 节点级：失败记录到 `agent_runs.errors`，由 Plan/Graph 决定是否继续；恢复走检查点/新线程。
