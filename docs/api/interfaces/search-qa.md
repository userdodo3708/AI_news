# API：检索与带引用问答

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| POST | `/api/v1/search` | 公开读 | 混合检索（关键词 + 向量 RRF） |
| POST | `/api/v1/qa` | viewer+ | 带引用问答，可选 SSE |

## POST /api/v1/search

```json
{
  "query": "多模态智能体的长期记忆评测",
  "filters": {"category": "paper", "source_id": null, "topic_id": null, "entity_id": null, "date_from": null, "date_to": null, "min_score": 60},
  "top_k": 8
}
```

- `query` 1~500；`top_k` 1~50。
- 响应：`{query, results: [{chunk_id, article_id, title, url, category, final_score, published_at, source_name, credibility_tier, snippet, rrf_score, keyword_rank, vector_rank, vector_similarity}], keyword_candidates, vector_candidates, vector_ok}`。
- `vector_ok=false` 表示 Embedding 不可用，已自动降级为关键词检索。

## POST /api/v1/qa

```json
{"question": "最近有哪些 Agent 记忆评测基准？", "top_k": 5, "stream": false}
```

- `question` 1~1000；`top_k` 1~20（默认 8）。
- 非流式响应：`{answer: "……[1][2]", citations: [{n, article_id, title, url}], retrieved, vector_ok, tokens_in, tokens_out, model}`。
- `stream=true`：SSE 返回整段 delta（当前非 token 级流式，TD-D17）。
- 无足够证据时拒答；引用编号与 `citations` 一一对应。
- 触发 Langfuse generation `qa.answer` 并记录 token/成本；如通过 run 上下文执行，记录到 `agent_runs`。
