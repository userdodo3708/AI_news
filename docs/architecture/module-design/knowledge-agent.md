# 模块设计：Knowledge Agent（事件、主题、知识条目）

> 代码：`backend/app/agents/knowledge.py`、`backend/app/prompts/knowledge.py`、`backend/app/services/topic_discovery.py`、`backend/app/workers/tasks/knowledge.py`。

## 1. 动作

| action | 触发 | 说明 |
|---|---|---|
| `ingest`（默认） | Beat `ingest-knowledge` 每 30 分钟 / composite 链路 | 选取已分析、未归入事件的近期文章，依次做实体合并、事件归并、主题关联、知识沉淀 |
| `reconcile` | Beat `knowledge-reconcile` 每日 03:00 / 订阅触发 `knowledge.reconcile_targets` | 无参数时全量：过期检查（`valid_to` 到期 → `outdated`）+ 最多 500 实体归一；带 `article_ids/entity_ids/topic_ids` 时**定向模式**（TD-D24）：目标文档幂等入库、仅目标范围内过期检查、目标实体归一、写 `reconcile_targets` 审计步骤 |
| `discover_topics` | Beat `discover-topics` 每日 02:30 | 候选话题发现：BERTopic 优先，缺依赖回退 TF-IDF，写入 `topics(origin=discovered, status=candidate)` |

## 2. 事件归并

- 只与最近 `event_active_window_days=7` 天的活跃事件比较。
- 条件：文章向量与事件质心余弦 ≥ 0.85 **且**（标题 jieba 词集合 Jaccard ≥ 0.3 **或** 实体重叠 ≥ 0.5）。
- 命中：文章加入事件，增量更新质心、`article_count`、`source_count`、`last_seen_at`；若新文章来源等级更高（T1 优先）则切换 canonical 主文章。
- 未命中：创建新事件，`verification_status` 依据来源等级判定：存在 T1/T2 为 `corroborated`，仅 T3/T4 为 `unverified`（人工/多源可后续升级为 `confirmed`）。

## 3. 主题归并

- 文章 tag 规范化为 slug → 归并到已有 topic 或新建（`origin=derived`）。
- `article_topics` 记录关联与得分（每篇最多 `topic_max_tags_per_article=5`）。
- 候选话题发现结果 `status=candidate`，可在后续人工/规则提升。

## 4. 实体归一

1. 规范化键（大小写、去符号）完全一致 → 合并。
2. 向量相似度候选（阈值 `entity_merge_similarity=0.92`）+ LLM 确认（`entity_merge_llm_confirm=true`）；无 LLM 时仅 ≥ 0.97 自动合并。
3. 合并：保留主实体，`merged_into` 指向主实体，`aliases`/`external_ids.merges` 记录审计，关联表改指主实体。

## 5. 知识条目

- 仅综合分 ≥ 75（`knowledge_min_score`）的文章进入知识沉淀，每篇最多 1 条（`knowledge_max_items_per_article`）。
- 内容类型 `kind`：`fact` / `definition` / `timeline` 等；带 `confidence`、`valid_from`、`valid_to`、`supersedes_id`、`version`。
- **强制引用**：先写 `knowledge_items`，再写 `knowledge_citations`（`article_id` + `chunk_id` + `quote`）；无引用不生成条目。
- **待证实规则**：`unverified` 事件的文章不得生成 `fact` 类知识条目。
- **冲突判定**：同实体 + 同主题 + 同标题的已有 active 条目：可由 LLM 判定 `supersedes`（旧 → superseded，新 `supersedes_id` 指向旧）或 `disputed`（双方 disputed）；无法判定时保守处理并记录。

## 5.1 订阅触发定向复核（TD-D24）

- 触发：`match_and_notify` 本轮**新创建**通知且分数达标时，注入的回调投递 `app.workers.tasks.knowledge.reconcile_targets`（`trigger_type=subscription`）。
- 目标来源：命中文章 ID、entity/topic 订阅目标 ID、命中文章关联的实体/主题 ID（各上限 20）；目标通过 Orchestrator 模板 `knowledge.reconcile` 的 `params` 传入。
- 行为：`_target_articles` 优先显式 `article_ids`，否则取目标实体/主题关联的近期高分已分析文章（上限 20）→ `_ingest_batch`（事件/主题/知识/冲突/实体归一幂等）→ 范围内过期置 `outdated`（范围为空时不误伤）→ 实体归一 → 审计步骤 `reconcile_targets`。重复执行不重复创建知识条目。
- 未新增 Langfuse 埋点位置（遵守 NFR-OBS-02），沿用运行根 trace 与 `agent_steps`。

## 5.2 知识冲突向量召回（TD-D23）

- 触发：`_write_knowledge` 精确同标题条目不存在、且文章分数 ≥ `knowledge_min_score`（75）时。
- 召回：查询同 `kind`、`status=active`、同实体或同主题的条目（无实体/主题时取最近 active 条目，上限 `knowledge_conflict_candidate_limit=30`）；对 `"{title}\n{content}"` 计算 Embedding 余弦相似度，过滤 ≥ `knowledge_conflict_similarity=0.82` 并取 Top-`knowledge_conflict_max_candidates=3`。
- 判定：逐个调用中档模型 `_judge_conflict`（`knowledge.v2` 提示词）；判为 `contradict=true` 时新建条目 `status=disputed`，候选条目同样置 `disputed`，写 `agent_steps(tool_name=conflict_recall)` 审计；不矛盾/Embedding 不可用/LLM 不可用时保守不标记冲突（原逻辑继续创建独立 active 条目）。
- 人工复核：沿用 `POST /api/v1/reviews`（`target_type=knowledge_item`）。
- 配置：`KNOWLEDGE_CONFLICT_RECALL_ENABLED`、`KNOWLEDGE_CONFLICT_SIMILARITY`、`KNOWLEDGE_CONFLICT_MAX_CANDIDATES`、`KNOWLEDGE_CONFLICT_CANDIDATE_LIMIT`。

## 6. 幂等与测试

- 事件：文章已有 `event_id` 则跳过；知识：按 `(article, event, title)` 查找已有条目。
- 单元：`test_knowledge_utils.py`、`test_topic_discovery.py`、`test_calibration.py`。
- 集成：`test_phase2_db.py`、`test_quality_baseline_db.py`、`test_reconcile_targets_db.py`（定向复核）、`test_phase3_db.py`（订阅触发回调）、`test_knowledge_conflict_db.py`（冲突向量召回）。
- 阈值校准：`scripts/calibrate_thresholds.py`（L4/事件阈值扫描，样本不足给 warning；调整默认值前须人工确认）。
