# 系统架构：分层、模块关系与数据流

## 1. 分层视图

```text
┌──────────────────────────────────────────────────────────────┐
│ 接入层  Next.js 前端 / MCP Server（只读 5 工具）/ 外部 Webhook │
├──────────────────────────────────────────────────────────────┤
│ 接口层  FastAPI app/api/v1/*  （鉴权、校验、序列化、SSE）      │
├──────────────────────────────────────────────────────────────┤
│ 服务层  app/services/*  （检索、评分、热度、趋势、订阅、评估…） │
├──────────────────────────────────────────────────────────────┤
│ 编排层  app/agents/orchestrator + app/graph（LangGraph）       │
├──────────────────────────────────────────────────────────────┤
│ 执行层  app/runtime（Agent Loop/工具/上下文/审计）             │
│         app/agents/{collector,analyst,knowledge,trend,report,reviewer} │
│         app/collectors/*  app/pipeline/*  app/prompts/*        │
├──────────────────────────────────────────────────────────────┤
│ 异步层  app/workers（Celery 队列 + Beat 13 项调度）            │
├──────────────────────────────────────────────────────────────┤
│ 数据层  PostgreSQL 16 + pgvector  |  Redis  |  S3/MinIO        │
├──────────────────────────────────────────────────────────────┤
│ 观测层  agent_runs/agent_steps  |  Langfuse  |  logging/alerts │
└──────────────────────────────────────────────────────────────┘
```

## 2. 模块关系

| 模块 | 目录 | 依赖 | 被依赖 |
|---|---|---|---|
| 配置/安全/LLM/Embedding/存储/观测 | `app/core/` | 环境变量、外部 SDK | 全部 |
| 数据模型/会话 | `app/db/` | SQLAlchemy | services、agents、api、workers |
| 运行时 | `app/runtime/` | core、db | agents、graph、workers |
| 图编排 | `app/graph/` | runtime、agents、db、LangGraph | workers |
| 专业 Agent | `app/agents/` | runtime、services、pipeline、prompts、db | graph、workers、api（部分同步调用） |
| 领域服务 | `app/services/` | db、core、pipeline | agents、api、workers |
| 采集与流水线工具 | `app/collectors/`、`app/pipeline/` | core、db | Collector/Analyst/Knowledge、scripts |
| 提示词 | `app/prompts/` | — | agents、services/interpretation |
| API 路由 | `app/api/v1/` | services、agents、security、db | 前端、外部调用方 |
| 异步任务 | `app/workers/` | graph、agents、services | Celery Beat / API 入队 |
| MCP | `app/mcp/` | services/search、db | 外部 Agent |

> 依赖方向原则：`api → services/agents → runtime/db/core`；禁止 `services` 反向 import `api`；禁止 `runtime` import `agents` 具体实现（Agent 通过 Registry 注入）。

## 3. 一次任务的执行时序

```text
POST /api/v1/runs {goal}
  └─ require_editor → services.runs.create_run(写 agent_runs queued)
     └─ submit_run(run_id) → Celery orchestration 队列 execute_agent_run
        └─ LangGraph invoke/stream（thread_id=run_id，PostgresSaver 检查点）
           ├─ plan 节点
           │   ├─ Orchestrator：模板优先（collect/analyze/knowledge/trend/report/qa/track/composite）
           │   │   或 强模型 Agent Loop + 只读工具生成 Plan（Pydantic DAG 校验 + 防环）
           │   └─ 写 agent_runs.plan / token_budget / max_steps
           ├─ execute 节点（循环）
           │   ├─ 选取依赖已满足的节点；无依赖冲突的节点用线程池并行
           │   ├─ 每个节点构造 AgentContext → Registry 取 Agent → 执行
           │   └─ 步骤/工具调用/LLM 调用写 agent_steps + Langfuse span/generation
           ├─ human_review 节点（条件触发 interrupt）
           │   └─ POST /runs/{id}/resume {decision: approve|reject} 恢复
           └─ finalize：汇总状态、token、cost_usd、checkpoint 摘要、告警
```

## 4. 异步任务与调度

- 队列：`orchestration`、`collect`、`analyze`、`knowledge`、`trend`、`report`、`maintenance`。
- Beat 13 项：信源派发、知识入库、指标、信号、外部信号、知识复核、话题发现、日报、周趋势、周报、订阅匹配、通知投递、快照保留期清理（详见 [async-tasks.md](module-design/async-tasks.md)）。
- 幂等：`agent_run_id`、`raw_documents.url_hash` 唯一、`(run_id, step_no)` 唯一、Redis 采集锁、指标主键 upsert。

## 5. 数据一致性要点

- `schema.sql` 是表结构基线；Alembic `0001_baseline` 直接执行它，后续变更只能通过新 revision 追加。
- 向量维度统一 `Vector(1024)`（5 个向量字段/索引：`events.centroid`、`article_chunks.embedding`、`entities.embedding`、`knowledge_items.embedding` 等，详见数据库文档）。
- 外部信号、指标、趋势信号均带版本字段（`heat_formula_version` / `detector_version`）。
- 观察值缺失时记 0 并标注，不写入推测值。

## 6. 部署拓扑

见 [development/deployment.md](../development/deployment.md)。默认 Compose：`postgres(pgvector)`、`redis`、`minio` + `minio-init`、`api`、`worker-orchestration`、`worker-collect`、`beat`，`frontend` 位于 `frontend` profile；生产覆盖 `docker-compose.prod.yml` 启用 PostgreSQL scram-sha-256 与必填密码。
