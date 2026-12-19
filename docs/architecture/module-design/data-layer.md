# 模块设计：统一知识数据层

> 代码：`backend/app/db/{base,models,session}.py`、根目录 `schema.sql`、`backend/alembic/`。表字典见 [database/schema.md](../../database/schema.md)。

## 1. 设计原则

- **单一数据层**：所有 Agent / Service / API 通过 SQLAlchemy ORM 访问同一套模型；表结构以 `schema.sql` 为基线，Alembic 记录增量迁移。
- **统一向量类型**：`app/db/base.py` 定义 `Vector(1024)`，5 个向量字段/索引统一 1024 维（bge-m3）。更换维度需同步修改所有 `vector(1024)` 字段与 HNSW 索引并重建。
- **枚举用 text + CHECK**：便于迁移与兼容。
- **时间统一 `timestamptz`**；主键 `BIGSERIAL`。
- **可追溯**：内容产出（要点、知识、趋势、报告）都有对应原文/分块引用表。

## 2. 表分组（27 张业务表）

| 分组 | 表 |
|---|---|
| 用户与认证 | `users` |
| 信源采集 | `sources`、`crawl_runs`、`raw_documents` |
| 内容 | `articles`、`article_chunks`、`events` |
| 知识图谱 | `entities`、`article_entities`、`entity_relations`、`topics`、`article_topics` |
| 趋势 | `external_signals`、`topic_metrics_daily`、`entity_metrics_daily`、`trend_signals` |
| 知识沉淀 | `knowledge_items`、`knowledge_citations` |
| 产出订阅 | `reports`、`report_citations`、`subscriptions`、`notifications` |
| 运行质量 | `agent_runs`、`agent_steps`、`reviews`、`eval_cases`、`eval_results` |

另有 LangGraph PostgresSaver 自动创建的 4 张检查点表与 `alembic_version`。

## 3. 关键字段与约束（评审增补 S1~S10）

| 编号 | 内容 |
|---|---|
| S1 | `subscriptions.source_id` + 按 `target_type` 校验目标列非空的 CHECK |
| S2 | `events.verification_status`（unverified/corroborated/confirmed） |
| S3 | `topic_metrics_daily`/`entity_metrics_daily` 增加 `heat_formula_version`；`trend_signals.detector_version` |
| S4 | `entity_metrics_daily` 补齐 `source_count`、`discussion_count` |
| S5 | `agent_runs.max_steps` |
| S6 | `articles.prompt_version`；`article_chunks.embedding_model` |
| S7 | 不改 schema：应用层 jieba 写 `tsv` |
| S8 | 不改 schema：快照失败保留 `raw_meta` 降级 |
| S9 | `users.password_hash`、`is_active` |
| S10 | `notifications.channel`、`status`、`error`、`attempt_count` |

## 4. 索引要点

- 唯一/幂等：`raw_documents.url_hash`、`raw_documents` content_hash 索引、`agent_steps(run_id, step_no)`、`article_chunks(article_id, chunk_index)`、`eval_cases` 任务/标注来源索引。
- 检索：`article_chunks.tsv` GIN、`article_chunks.embedding` HNSW cosine、`knowledge_items.embedding` HNSW、`events.centroid` HNSW、`articles.title_trgm` / `entities.name_trgm` GIN trgm。
- 时间/筛选：`articles(published_at)`、`articles(category, published_at)`、`trend_signals(period_end, trend_type)` 等。

## 5. 访问约定

- 会话：`SessionLocal` / `get_db` 依赖，任务内使用上下文管理器；不在模块级缓存 Session。
- 迁移：任何表结构改动 → 更新 `schema.sql`（基线文档）**并**新增 Alembic revision（详见 [database/migrations.md](../../database/migrations.md)）。
- 禁止在代码中直接拼接字符串 SQL（除只读健康检查）；需要特殊查询使用 SQLAlchemy 表达式。
