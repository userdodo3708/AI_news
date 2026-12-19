# 模块设计：记忆系统（Memory System）

> 在本项目中，「记忆」指 **共享知识数据层 + 可检索长期记忆**：文章、分块向量、实体、事件、主题、知识条目、趋势指标与审计记录。系统没有独立的对话会话记忆存储；单次任务的过程状态由 LangGraph 检查点保存。

## 1. 记忆分层

| 层 | 存储 | 生命周期 | 用途 |
|---|---|---|---|
| 工作记忆（单节点） | Agent 进程内消息列表 | 单次 Loop 调用 | 推理上下文；超出预算按 [context-manager.md](context-manager.md) 压缩 |
| 流程状态记忆 | LangGraph PostgresSaver 检查点 + `agent_runs.checkpoint` 摘要 | 跨节点/跨进程恢复 | 节点间状态、人工中断恢复 |
| 运行审计记忆 | `agent_runs`、`agent_steps` | 长期 | 步骤、工具调用、token、成本、错误复现 |
| 长期知识记忆 | `articles`、`article_chunks`（1024 维向量 + tsv）、`events`、`entities`、`topics`、`knowledge_items` + `knowledge_citations` | 长期，带状态与有效期 | 检索、问答、趋势、报告的事实依据 |
| 热度/趋势记忆 | `external_signals`、`topic_metrics_daily`、`entity_metrics_daily`、`trend_signals` | 每日累积 | 趋势判断与证据回溯 |
| 评价记忆 | `reviews`、`eval_cases`、`eval_results` | 长期 | 质量回归与人工校验 |

## 2. 写入路径（谁写什么）

| 写入者 | 表 |
|---|---|
| Collector | `sources` 状态、`crawl_runs`、`raw_documents`、快照对象存储 |
| Analyst | `articles`、`article_chunks`、`entities`、`article_entities`、`entity_relations`、`article_topics`（实体归一合并） |
| Knowledge | `events`、`topics`、`article_topics`、`knowledge_items`、`knowledge_citations` |
| Trend | `external_signals`、`topic_metrics_daily`、`entity_metrics_daily`、`trend_signals` |
| Report | `reports`、`report_citations` |
| Reviewer | `reviews` |
| Subscription | `subscriptions`、`notifications` |
| Runtime/Graph | `agent_runs`、`agent_steps` |
| 评估脚本 | `eval_cases`、`eval_results` |
| 用户/认证 | `users` |

## 3. 读取路径（检索与引用）

- **混合检索**（`app/services/search.py`）：关键词通道（`article_chunks.tsv` tsquery OR + 停用词过滤）与向量通道（pgvector cosine）各取候选，RRF 融合并按文章去重；向量通道不可用时自动降级为关键词检索并返回 `vector_ok=false`。
- **带引用问答**：先检索，再让强模型基于证据回答，回答中引用编号 `[n]` 映射到 `citations`；无足够证据时拒答。
- **知识检索**：`knowledge_items` 带 `status/kind/entity_id/topic_id` 过滤 + 向量索引；MCP `search_knowledge` 只读。
- **图谱**：实体关系 1~2 跳子图查询（`GET /api/v1/graph`）。

## 4. 知识时效与冲突

```text
active ──▶ superseded（被新条目取代，supersedes_id 指向旧条目）
active ──▶ disputed（证据冲突，待人工判定）
active ──▶ outdated（过期/valid_to 到期）
```

- 每天 03:00 `knowledge-reconcile` 复核过期与冲突。
- 所有 `knowledge_citations` 必须指向真实文章/分块与原文 quote；无引用的条目不入库。
- 仅有 T3/T4 来源的事件（`events.verification_status=unverified`）不产生事实类知识条目。

## 5. 隐私与边界

- 默认只存摘要与元数据；原文快照只在对象存储内部使用，不对外返回全文。
- Langfuse/日志不记录 API Key、Cookie、鉴权头；只记录 `user_id`。
- Embedding 模型变更必须重建全部 `article_chunks` / `entities` / `knowledge_items` 向量（`scripts/reindex_embeddings.py`），否则长期记忆空间不一致。
