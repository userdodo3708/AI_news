# 模块设计：Analyst（分析、评分与向量化）

> 代码：`backend/app/agents/analyst.py`、`backend/app/prompts/analyst.py`、`backend/app/pipeline/{chunking,tokenizer,evidence,dedup}.py`、`backend/app/services/scoring.py`、`backend/app/core/embeddings.py`。

## 1. 动作

`AnalystAgent.run(ctx, action="analyze_batch", **params)`：

- 选取未分析的 `raw_documents`（默认批量上限 `analyst_batch_limit=20`，支持参数限制条数）。
- 逐篇 `_analyze_one`：加载正文（由对象存储或 raw_meta 降级）→ 粗筛 → 深度分析 → 证据校验 → 评分 → 分块向量化 → L4 判重 → 写库。

## 2. 处理步骤

1. **粗筛（小模型）**：取正文前 1500 字符，输出质量分（0~100）；低于 30 直接标记跳过深度分析。
2. **深度分析（中档模型）**：一次结构化输出分类（model/paper/tool/open_source/funding/policy/application/infrastructure/other 等）、摘要、摘要中文（可选）、要点+原文证据、重要性/新颖度评分、标签、实体与关系。
3. **证据校验**：`pipeline/evidence.py` 对每条要点 `evidence` 做原文子串校验（规范化空白/标点），不匹配即丢弃并审计；不写无证据要点。
4. **评分**：`scoring.final_score`（0.45/0.30/0.25）+ `credibility_score`（来源等级 + 多源佐证，T3/T4 无一手佐证上限 60）+ `decide` 阈值分流（<40 reject；40~59 metadata_only；60~74 standard；≥75 featured）。
5. **分块与向量**：`pipeline/chunking.py`（800 字、重叠 100）+ `tokenizer.py`（jieba 分词写入 `article_chunks.tsv`）+ `EmbeddingClient`（1024 维，`local_onnx` 默认）。
6. **L4 判重**：`pipeline/dedup.multi_chunk_similarity` 计算与近期文章的相似度（多 chunk 最大/质心），≥ `L4_DUPLICATE_THRESHOLD=0.95` 写 `articles.duplicate_of`，判重结果审计到 `agent_steps`，不写 chunks。
7. **实体与关系**：综合分 ≥ 60 时解析并入库 `entities`（归一化/合并）、`article_entities`、`entity_relations`（仅合法关系类型，置信度落库）。
8. **标签转主题**：tag → `topics`（Knowledge 阶段归并），供后续事件/知识使用。

## 3. 版本与可重跑

- 文章记录 `model_version`、`prompt_version`（例如 `analyst.summary.v1`）、`analyzed_at`。
- 更换模型/提示词：跑 `scripts/eval_regression.py`（六类任务、`--compare`、`--label-source auto|human|baseline`）并与基线对比，不回归才切换。
- 向量模型变更：运行 `scripts/reindex_embeddings.py`（增量/`--all`/`--batch-size`/`--dry-run`）。

## 4. 配置

`ANALYST_BATCH_LIMIT`、`ANALYST_SCREEN_MAX_CHARS`、`ANALYST_SCREEN_MIN_QUALITY`、`ANALYST_MAX_CONTENT_CHARS`、`CHUNK_SIZE_CHARS`、`CHUNK_OVERLAP_CHARS`、`L4_DUPLICATE_THRESHOLD`。

## 5. 测试

- 单元：`test_analyst_utils.py`、`test_scoring.py`、`test_l4_dedup.py`、`test_evaluation.py`。
- 集成：`test_analyst_db.py`、`test_quality_baseline_db.py`。
- 真实模型冒烟：`scripts/smoke_analyst.py`。
