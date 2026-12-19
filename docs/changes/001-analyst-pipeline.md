# 001 分析流水线（Analyst）：粗筛、忠实摘要、评分、向量化与 L4 去重

- 关联：`/changes/completed/002-phase1-mvp/`；需求 FR-ANA-01~05、FR-COL-03、FR-KB-06；ADR-003、ADR-004、ADR-005、ADR-006
- 时间：2026-12-15

## 背景与目标

把 `raw_documents` 转化为可检索、可评分、可回溯的结构化文章：低成本粗筛 + 高质量深度分析，证据逐字校验防止幻觉，向量化支持语义/跨语言检索，多 chunk 判重补齐 L4。

## 技术方案

1. **两段式模型调用**：小模型粗筛（前 1500 字，质量分 < 30 跳过）→ 中档模型深度分析（分类、摘要、`key_points[{point,evidence}]`、重要性/新颖度、标签、实体关系）。
2. **证据校验**：`app/pipeline/evidence.py` 规范化空白/标点后对 `evidence` 做原文子串匹配；不匹配丢弃并审计。
3. **评分**（`services/scoring.py`，`scoring_v1`）：`0.45·importance + 0.30·novelty + 0.25·credibility`；可信度按 T1~T4 基准 + 多源佐证 + T3/T4 上限 60；阈值 40/60/75 分流。
4. **分块与向量**：800 字/重叠 100；Embedding 1024 维（`local_onnx` bge-m3）；jieba 分词写 `article_chunks.tsv`；`(article_id, chunk_index)` upsert。
5. **L4 判重**：`pipeline/dedup.multi_chunk_similarity` 计算多 chunk 最大/质心相似度，≥ 0.95 写 `articles.duplicate_of`，不写 chunks，审计 `agent_steps`。
6. **实体关系**：综合分 ≥ 60 才抽取入库；实体归一化/合并；关系只保留合法 predicate。

## 影响分析

- 数据库：`articles`（`model_version`、`prompt_version`、`duplicate_of`）、`article_chunks`（`embedding_model`、`tsv`）、`entities`、`article_entities`、`entity_relations`、`article_topics`。
- 配置：`ANALYST_*`、`CHUNK_*`、`L4_DUPLICATE_THRESHOLD`、`SCORING_VERSION`、`EMBEDDING_*`。
- 成本：粗筛小模型 + 仅高分做实体关系；每次 LLM 调用记录 tokens 与成本。
- 降级：Embedding 不可用时检索自动降级关键词（`vector_ok=false`）；证据不匹配直接丢弃。

## 验证证据

- 单元：`test_analyst_utils.py`、`test_scoring.py`、`test_l4_dedup.py`、`test_evaluation.py`。
- 集成：`test_analyst_db.py`、`test_quality_baseline_db.py`。
- 真实模型 run 29：4/4 analyzed、11,348 tokens；两篇 T2 报道共 4 条编造证据被丢弃；80.45 分文章 12 实体/8 关系；中文查询跨语言命中英文论文 Top1（0.5852）。

## 遗留

- `FR-ANA-05` 批量重跑入口与人工金标待补。
- 评分阈值与权重校准依赖人工金标（TD-10）。
