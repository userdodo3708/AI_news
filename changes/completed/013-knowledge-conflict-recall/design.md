# 013 Design

- 配置（`core/config.py`）：`knowledge_conflict_recall_enabled=true`、`knowledge_conflict_similarity=0.82`、`knowledge_conflict_max_candidates=3`、`knowledge_conflict_candidate_limit=30`。
- `KnowledgeAgent._write_knowledge`：精确同标题条目不存在时调用 `_recall_conflict_candidate`：
  1. 查询同 `kind`、状态 `active`、同实体或同主题的候选（无实体/主题时取最近 active 条目，上限 `candidate_limit`）；
  2. 以 `f"{title}\n{content}"` 计算 Embedding 余弦相似度，过滤 ≥ 阈值并按相似度降序取前 N；
  3. 复用 `_judge_conflict`（medium tier）逐个判定；返回 `contradict=true` 时创建新条目（`disputed`）、旧条目标记 `disputed`、写审计步骤 `conflict_recall`（article_id/candidate_id/similarity/decision）。
- 保守策略：Embedding 不可用、LLM 不可用/失败、判为不矛盾均不标记冲突；旧行为不变。
- 人工复核：沿用 `/api/v1/reviews` 对 `target_type=knowledge_item` 的审核入口。
- 无 schema 变更、无新增 Langfuse 埋点位置（仅 `agent_steps` 审计）。
