# 014 知识冲突向量召回与 LLM 判定（TD-D23）

- 关联：`/changes/completed/013-knowledge-conflict-recall/`；阶段 4 任务 #10（P2）；FR-KB-04、TD-D23；ADR-003
- 时间：2026-12-20

## 背景与目标

原冲突判定只覆盖「同实体+同主题+同标题」，标题不同但语义相近的矛盾结论会漏判。增加向量相似召回 + LLM 判定，扩大冲突发现范围，并保留人工复核入口。

## 技术方案

1. 配置：`KNOWLEDGE_CONFLICT_RECALL_ENABLED=true`、`KNOWLEDGE_CONFLICT_SIMILARITY=0.82`、`KNOWLEDGE_CONFLICT_MAX_CANDIDATES=3`、`KNOWLEDGE_CONFLICT_CANDIDATE_LIMIT=30`。
2. `KnowledgeAgent._recall_conflict_candidate`：
   - 查询同 `kind`、`status=active`、同实体或同主题的候选；无实体/主题时取最近 active 条目（上限 `candidate_limit`）；
   - 用 `EmbeddingClient.embed_texts` 计算 `"{title}\n{content}"` 的向量余弦相似度，过滤 ≥ 阈值并取 Top-N；
   - 逐个调用既有 `_judge_conflict`（中档模型）；返回 `contradict=true` 的候选。
3. `_write_knowledge`：精确同标题条目不存在时走向量召回；命中矛盾则新建条目 `status=disputed`，候选条目 `status=disputed`，写入 `agent_steps(tool_name=conflict_recall)` 审计（article_id、candidate_id、similarity、decision）。
4. 保守策略：Embedding 不可用、LLM 不可用/失败或判定不矛盾时不标记冲突，保持原行为（可创建独立 active 条目）。
5. 人工复核：沿用 `/api/v1/reviews` 的 `target_type=knowledge_item` 审核入口；无 schema 变更、无新增 Langfuse 埋点位置。

## 影响分析

- 数据库：无 schema 变更；更新 `knowledge_items.status/updated_at`。
- 成本：仅当存在同实体/主题 active 候选且需要写入高价值知识时调用 Embedding + 最多 N 次中档 LLM 判定，受知识沉淀阈值（≥75）限制。
- 风险：相似但主题互补的条目会被 LLM 判为不矛盾而不标记；LLM 不可用时退回原逻辑。

## 验证证据

- 集成 `test_knowledge_conflict_db.py`（2 例）：
  - 两篇文章标题不同、同实体/主题；FakeEmbeddings 相似度 1.0 + FakeLLM `contradict=true` → 旧条目 `disputed`、新条目 `disputed` 且有 citation，`agent_steps` 含 `conflict_judge`、`conflict_recall`；
  - LLM 不可用 → `knowledge_disputed=0`，两条条目均 active。
- 全量：**350 passed**（322 单元 + 28 DB 集成），ruff 通过。

## 遗留

- 跨语言相似度阈值与真实数据召回效果需人工金标/真实样本评估；冲突召回当前仅限同实体/主题 active 条目。
