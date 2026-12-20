# 数据库表字典（schema.sql）

> 权威定义：根目录 [`schema.sql`](../../schema.sql)（497 行）；ORM 映射：`backend/app/db/models.py`。以下列出每张表的用途与核心字段，字段全集以 SQL 为准。

## 1. 用户

### users
`id, email, display_name, role, password_hash, is_active, created_at`
- `role CHECK IN ('admin','editor','viewer')`；`email UNIQUE`；`password_hash` 为 Argon2id。

## 2. 信源采集

### sources
`id, name, source_type, homepage_url, feed_url, fetch_method, language, credibility_tier, source_weight, fetch_interval_minutes, robots_allowed, store_full_text, enabled, config, last_fetched_at, last_status, consecutive_failures, created_at`
- `fetch_method IN ('rss','api','html','playwright','github_api')`；`credibility_tier 1..4`；`UNIQUE(homepage_url, feed_url)`；`config` 存站点选择器/分页/seed_key 等。

### crawl_runs
`id, source_id, agent_run_id, started_at, finished_at, status, items_found, items_new, error`
- `status IN ('running','success','partial','failed')`。

### raw_documents
`id, source_id, crawl_run_id, url, canonical_url, url_hash, content_hash, simhash, title, published_at, fetched_at, http_status, snapshot_path, raw_meta`
- `url_hash` 唯一；`raw_meta` 存去重标记、作者/时间兜底等。

## 3. 内容

### events
`id, title, summary, event_type, first_seen_at, last_seen_at, article_count, source_count, heat_score, status, verification_status, canonical_article_id, centroid, created_at`
- `verification_status IN ('unverified','corroborated','confirmed')`；`centroid vector(1024)` + HNSW。

### articles
`id, raw_document_id, source_id, event_id, duplicate_of, url, title, author, language, published_at, body_text, summary, summary_zh, key_points, category, tags, importance_score, novelty_score, credibility_score, final_score, status, model_version, prompt_version, analyzed_at, created_at`
- `key_points` 为 `[{point, evidence}]`；`duplicate_of` 指向原文章；索引含 `published_at`、`event_id`、`(category, published_at)`、`tags` GIN、`title` trgm GIN。

### article_chunks
`id, article_id, chunk_index, content, token_count, embedding, embedding_model, tsv`
- `(article_id, chunk_index)` 唯一；`embedding vector(1024)` HNSW；`tsv` GIN（jieba 分词）。

## 4. 知识图谱

### entities
`id, name, canonical_name, entity_type, aliases, description, external_ids, embedding, first_seen_at, last_seen_at, mention_count, merged_into, created_at`
- `merged_into` 实体归一合并；`aliases` GIN；`name` trgm GIN。

### article_entities
`article_id, entity_id, role, mention_count, confidence`

### entity_relations
`id, subject_id, predicate, object_id, article_id, confidence, valid_from, valid_to, created_at`

### topics
`id, name, slug, description, parent_id, keywords, embedding, origin, is_emerging, status, created_at`
- `origin`：`derived`（tag）或 `discovered`（话题发现）；`status` 如 `candidate`。

### article_topics
`article_id, topic_id, score`

## 5. 趋势

### external_signals
`id, entity_id, article_id, signal_type, value, captured_at`
- `signal_type` 允许：`github_stars`、`github_forks`、`hn_points`、`hn_comments`、`reddit_score`、`reddit_comments`、`hf_likes`、`hf_downloads`、`arxiv_citations`（迁移 `0004_reddit_comments` 补 `reddit_comments`）。

### topic_metrics_daily / entity_metrics_daily
`topic_id | entity_id, metric_date, event_count, article_count, weighted_score, source_count, github_stars_delta, discussion_count, heat_score, growth_rate_7d, heat_formula_version`
- 主键 `(topic_id/entity_id, metric_date)`，upsert 可重算。

### trend_signals
`id, trend_type, topic_id, entity_id, period_start, period_end, strength, explanation, evidence, detector_version, created_at`
- `trend_type ∈ emerging|surging|declining|co_occurrence`；`evidence` JSON 证据列表。

## 6. 知识沉淀

### knowledge_items
`id, kind, title, content, entity_id, topic_id, status, supersedes_id, confidence, valid_from, valid_to, embedding, created_by_run, created_at, updated_at`
- `status IN ('active','outdated','superseded','disputed')`；`embedding vector(1024)` HNSW；索引 `(status, kind)`。

### knowledge_citations
`knowledge_item_id, article_id, chunk_id, quote, stance`

## 7. 产出与订阅

### reports
`id, report_type, title, period_start, period_end, topic_id, content_md, status, agent_run_id, published_at, created_at`
- `report_type IN ('daily','weekly','custom',...)`；`status` 如 `reviewing`、`published`、`waiting_review`。

### report_citations
`report_id, ref_no, article_id`

### subscriptions
`id, user_id, target_type, topic_id, entity_id, source_id, keyword_query, min_score, channel, frequency, active, created_at`
- S1：CHECK 按 `target_type` 校验目标列非空；`channel IN ('in_app','email','webhook')`；`frequency IN ('realtime','daily','weekly')`。

### notifications
`id, subscription_id, article_id, event_id, channel, status, attempt_count, error, sent_at, read_at, created_at`
- S10；`(subscription_id, article_id)` 去重语义由服务层保证。

## 8. 运行质量

### agent_runs
`id, user_id, trigger_type, goal, status, plan, checkpoint, token_budget, max_steps, tokens_used, cost_usd, langfuse_trace_id, error, started_at, finished_at, created_at`
- `cost_usd numeric(10,4)` 累加各步骤 LLM 成本；`max_steps`（S5）；`langfuse_trace_id` 根 trace。

### agent_steps
`id, run_id, step_no, agent_name, tool_name, input, output, tokens_in, tokens_out, latency_ms, status, error, created_at`
- `(run_id, step_no)` 唯一；`input/output` JSON 截断保存。**注意**：`cost_usd` 不在 `agent_steps`，由 `recorder.record_step` 累加到 `agent_runs.cost_usd`。

### reviews
`id, target_type, target_id, check_type, verdict, details, reviewer_type, reviewer_id, agent_run_id, created_at`

### eval_cases
`id, task_type, input_ref, expected, label_source, labeled_by, labeled_at, notes, created_at`
- `label_source IN ('human','baseline','model')`（0003 迁移）；索引 `(task_type, label_source)`。

### eval_results
`id, eval_case_id, model_version, prompt_version, actual, score, created_at`

## 9. 约束速查

- `schema.sql` §12 默认账号种子：开发/非生产环境有效；生产由迁移/脚本跳过弱密码。
- 迁移追加：`0002_seed_default_users`（默认账号，非生产）、`0003_eval_label_source`（评估标注来源）。
- LangGraph 检查点表（`checkpoints`、`checkpoint_blobs`、`checkpoint_writes`、`checkpoint_migrations` 等）由 PostgresSaver 自动管理，不在 `schema.sql` 中。
