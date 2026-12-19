# 功能需求：知识沉淀（Knowledge Base）

## 需求条目

| ID | 需求 | 状态 | 实现 |
|---|---|---|---|
| FR-KB-01 | 文章、实体、主题、事件、关系的结构化存储 | ✅ | 27 张表（见 [schema.md](../../database/schema.md)） |
| FR-KB-02 | 同一事件多篇报道合并为一个事件，以事件为单位统计热度 | ✅ | `app/agents/knowledge.py`：与 7 天内活跃事件比较，余弦 ≥ 0.85 且标题/实体重叠满足条件则归并；T1 优先 canonical |
| FR-KB-03 | 沉淀事实、定义、时间线等知识条目，带版本、有效期与可信度 | ✅ | `knowledge_items`（kind/status/confidence/valid_from/valid_to/version）；仅综合分 ≥ 75 入库，每篇最多 1 条 |
| FR-KB-04 | 新旧知识冲突标记 `superseded`/`disputed`，过期标记 `outdated` | ✅ | `knowledge.reconcile` 每日 03:00；同实体+同主题+同标题命中冲突判定 |
| FR-KB-05 | 每条知识可回溯原文；仅 T3/T4 来源事件标记「待证实」，不写事实类知识条目 | ✅ | `knowledge_citations` 强制非空（chunk + quote）；`events.verification_status` |
| FR-KB-06 | 语义 + 关键词混合检索 | ✅ | `app/services/search.py`：tsquery OR + 停用词 + 向量通道，RRF 融合、按文章去重，向量失败自动降级关键词 |
| FR-KB-07 | 带引用问答 | ✅ | `POST /api/v1/qa`：强模型检索问答，回答带 `[n]` 引用；无证据拒答；支持 SSE（整段 delta） |

## 知识状态机

```text
active ──(新证据取代)──▶ superseded
   │
   ├──(证据冲突)──▶ disputed
   └──(有效期到期/过时)──▶ outdated
```

- 事实类（`fact`）知识条目不得来源于 `unverified` 事件。
- 每条知识必须有 `knowledge_citations`（`article_id`、可选 `chunk_id`、`quote`）。
- 实体归一：向量相似度候选 + LLM 确认；高置信（≥0.97）可自动合并，合并记录写入 `external_ids.merges`，原实体 `merged_into` 指向新实体。
- 主题：文章 tag → `topics(origin=derived)`；候选话题发现 `services/topic_discovery.py`（BERTopic 优先、TF-IDF 回退）→ `origin=discovered`、`status=candidate`。

## 验收与测试

- 单元：`test_knowledge_utils.py`、`test_phase1_utils.py`、`test_topic_discovery.py`。
- 集成：`tests/integration/test_phase2_db.py`、`test_quality_baseline_db.py`。
- 评估：`qa` Recall@5、`dedup` 指标见 [eval.md](../../testing/test-cases/eval.md)。
