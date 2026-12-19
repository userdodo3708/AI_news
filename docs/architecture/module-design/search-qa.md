# 模块设计：混合检索与带引用问答

> 代码：`backend/app/services/search.py`、`backend/app/agents/report.py`（`_qa`）、`backend/app/api/v1/search.py`、`backend/app/pipeline/tokenizer.py`。

## 1. 混合检索（`POST /api/v1/search`）

```text
query
 ├─ 关键词通道：jieba 分词/停用词 → article_chunks.tsv tsquery（OR）→ 候选 + 排名
 └─ 向量通道：EmbeddingClient.embed(query) → pgvector cosine（HNSW）→ 候选 + 排名
        │
    RRF 融合：score = Σ 1/(k + rank)（k 默认 60 量级）
        └─ 按文章去重（保留最高分片段）→ top_k 结果
```

- 过滤条件：`category`、`source_id`、`topic_id`、`entity_id`、`date_from`、`date_to`、`min_score`。
- 返回：`results[{chunk_id, article_id, title, url, category, final_score, published_at, source_name, credibility_tier, snippet, rrf_score, keyword_rank, vector_rank, vector_similarity}]`、`keyword_candidates`、`vector_candidates`、`vector_ok`。
- 降级：Embedding 不可用或向量通道失败时自动只走关键词通道并返回 `vector_ok=false`，不报错中断。
- 中文检索：应用层 jieba 写 `tsv`，不依赖 PostgreSQL 中文分词扩展（Q3）。

## 2. 带引用问答（`POST /api/v1/qa`）

1. 先按问题检索（默认 `top_k=8`，上限 20）获得证据片段与文章。
2. 强模型基于证据回答，只能引用提供的材料；输出带 `[n]` 编号引用。
3. 解析回答引用并映射为 `citations[{n, article_id, title, url}]`；证据不足时拒答（无证据不编造）。
4. 记录 token、成本与运行 trace（若通过 run 执行则写 `agent_runs`），返回 `answer/citations/retrieved/vector_ok/tokens_in/tokens_out/model`。
5. `stream=true` 时走 SSE 返回整段 delta（非 token 级流式，TD-D17）。

## 3. 权限与审计

- `/search` 公开读取；`/qa` 需要登录（`require_viewer`，问答消耗模型配额）。
- 问答调用记录 Langfuse generation（`qa.answer`，T-11/T-15 相关），便于 token/成本与质量评估。

## 4. 测试

- 单元：`test_phase1_utils.py`。
- 集成：`test_phase1_db.py`（检索/问答落库与引用）。
- 评估：`tests` 外 `scripts/eval_regression.py --task qa`（Recall@K）；实测 Recall@5=100%（本地向量通道）；中文查询跨语言命中英文论文。
