# 002 Knowledge Agent：事件归并、主题、实体归一与知识四状态

- 关联：`/changes/completed/003-phase2-knowledge-trend/`；需求 FR-KB-01~05、FR-QA-04、NFR-TRACE-01/03；ADR-002、ADR-003、ADR-004
- 时间：2026-12-16；补齐实体向量合并与候选话题发现 2026-12-17

## 背景与目标

以事件而非文章计数；把同事件多篇报道归并、实体归一、tag 归并为主题，并把高价值内容沉淀为带引用、带时效状态的知识条目；对待证实内容设限。

## 技术方案

1. **事件归并**：`KnowledgeAgent._match_event` 与最近 7 天活跃事件比较：余弦 ≥ 0.85 且（标题 Jaccard ≥ 0.3 或实体重叠 ≥ 0.5）；命中则更新质心/计数/canonical（T1/T2 优先）；未命中新建事件并按来源等级判 `corroborated` 或 `unverified`。
2. **主题归并**：文章 tag → `topics(slug)` 归并（`origin=derived`）；`article_topics` 记录得分；`discover_topics` 每日 02:30 用 BERTopic（回退 TF-IDF）产出 `origin=discovered, status=candidate`。
3. **实体归一**：规范化键一致直接合并；向量候选（≥ 0.92）+ LLM 确认；无 LLM 仅 ≥ 0.97 自动合并；写 `merged_into` 与 `external_ids.merges` 审计。
4. **知识条目**：综合分 ≥ 75 才入库，每篇最多 1 条；`kind/status/confidence/valid_from/valid_to/supersedes_id/version`；强制写 `knowledge_citations(article_id, chunk_id, quote)`；`unverified` 不生成 `fact`。
5. **冲突与时效**：同实体+同主题+同标题命中已有 active 条目时 LLM 判定 `supersedes` / `disputed`；每日 03:00 `reconcile` 处理过期与冲突。

## 影响分析

- 表：`events`、`topics`、`article_topics`、`knowledge_items`、`knowledge_citations`、`entities`、`article_entities`、`entity_relations`。
- 调度：Beat 新增 `ingest-knowledge`(1800s)、`discover-topics`(02:30)、`knowledge-reconcile`(03:00)。
- 配置：`event_merge_*`、`knowledge_min_score=75`、`knowledge_max_items_per_article=1`、`topic_max_tags_per_article=5`、`entity_merge_*`、`topic_cluster_*`。
- 依赖：`embeddings`（向量合并与话题向量）；可选 `bertopic`（缺失回退 TF-IDF）。

## 验证证据

- 单元：`test_knowledge_utils.py`、`test_topic_discovery.py`、`test_calibration.py`。
- 集成：`test_phase2_db.py`（事件合并/unverified/知识引用/实体合并）、`test_quality_baseline_db.py`（向量合并、话题聚类）。
- 实库：9 篇 → 9 事件（7 corroborated / 2 unverified）、42 主题、1 fact 知识条目 + 1 引用、无无引用条目。

## 遗留

- 冲突召回仅同实体+同主题+同标题，表述差异大可能漏判（TD-D23）。
- ~~订阅命中触发定向 reconcile 未实现（FR-SUB-03 🟡 / TD-D24）~~ → 2026-12-20 关闭（见 [011-subscription-targeted-reconcile.md](011-subscription-targeted-reconcile.md)）。
- 事件/判重阈值需在真实转载样本上校准后人工确认。
