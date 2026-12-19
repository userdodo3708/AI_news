# 数据库总览

- 目标库：PostgreSQL 15+（本地与 CI 使用 `pgvector/pgvector:pg16`）。
- 扩展：`vector`（pgvector）、`pg_trgm`。
- 基线脚本：根目录 [`schema.sql`](../../schema.sql)（27 张业务表 + 索引 + 评审增补 S1~S10）。
- ORM：`backend/app/db/models.py`（SQLAlchemy 2.x，`Vector(1024)` 类型在 `backend/app/db/base.py`）。
- 迁移：Alembic，`backend/alembic/versions/0001_baseline.py` 直接执行 `schema.sql`；后续版本 `0002_seed_default_users`、`0003_eval_label_source`。
- LangGraph PostgresSaver 会在同库创建 4 张检查点表；`alembic_version` 记录迁移版本。

## 数据分组

| 分组 | 表 | 说明 |
|---|---|---|
| 用户 | `users` | 内置账号、角色、Argon2id 哈希 |
| 信源采集 | `sources`、`crawl_runs`、`raw_documents` | 信源配置、抓取记录、原始文档与去重哈希 |
| 内容 | `articles`、`article_chunks`、`events` | 分析后文章、分块与向量、事件聚类 |
| 知识图谱 | `entities`、`article_entities`、`entity_relations`、`topics`、`article_topics` | 实体、关系、主题 |
| 趋势 | `external_signals`、`topic_metrics_daily`、`entity_metrics_daily`、`trend_signals` | 外部热度信号、每日指标、趋势信号 |
| 知识沉淀 | `knowledge_items`、`knowledge_citations` | 知识条目与强制引用 |
| 产出订阅 | `reports`、`report_citations`、`subscriptions`、`notifications` | 报告、引用、订阅、通知 |
| 运行质量 | `agent_runs`、`agent_steps`、`reviews`、`eval_cases`、`eval_results` | 运行审计、审核、评估 |

## 向量字段（统一 1024 维）

| 表.字段 | 用途 | 索引 |
|---|---|---|
| `events.centroid` | 事件质心，新文章归并 | HNSW cosine |
| `article_chunks.embedding` | 文章分块语义检索 | HNSW cosine |
| `entities.embedding` | 实体向量合并/检索 | 无 HNSW（模型字段） |
| `topics.embedding` | 主题向量 | 无 HNSW（模型字段） |
| `knowledge_items.embedding` | 知识条目语义检索 | HNSW cosine |

> CLAUDE.md 提到「5 个 `vector(1024)` / 3 个 HNSW」：当前 5 个向量列、3 个 HNSW 索引（`events.centroid`、`article_chunks.embedding`、`knowledge_items.embedding`）。
> 更换 Embedding 模型或维度时，必须同步修改 `schema.sql`、`app/db/base.py`/模型、所有 `vector(1024)` 与索引，并对全部向量数据执行 `backend/scripts/reindex_embeddings.py --all`。

## 数据生命周期

```text
raw_documents ─▶ articles ─▶ article_chunks ─▶ events ─▶ knowledge_items
                     │              │             │
                     └─ entities ◀──┘             └─▶ topic/entity metrics ─▶ trend_signals
                     └─ reports/report_citations ─▶ published
subscriptions ─▶ notifications
reviews / eval_cases / eval_results / agent_runs / agent_steps 长期保留用于审计与回归
```

## 备份与持久化

- 本地 Docker 数据卷：`ai-radar_pgdata`、`ai-radar_miniodata`；`docker compose down` 不丢数据，`down -v` 才会删除。
- 生产备份与恢复流程见 [deployment.md](../development/deployment.md)。
