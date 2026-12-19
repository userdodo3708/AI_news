# 功能需求：内容理解与价值评分（Analyst）

## 需求条目

| ID | 需求 | 状态 | 实现 |
|---|---|---|---|
| FR-ANA-01 | 自动分类（模型、论文、工具、开源、融资、政策、应用、基础设施等） | ✅ | `app/agents/analyst.py`、`app/prompts/analyst.py`（小模型粗筛 → 中档模型深度分析） |
| FR-ANA-02 | 生成忠实摘要与要点，每个要点附原文证据 | ✅ | 要点 `evidence` 逐字子串校验（`app/pipeline/evidence.py`），校验失败丢弃，不写入无证据要点 |
| FR-ANA-03 | 抽取实体与关系（公司、模型、人物、技术、仓库、论文、基准） | ✅ | 实体与 `entity_relations` 写库；仅综合分 ≥ 60 做实体关系抽取 |
| FR-ANA-04 | 按重要性、新颖度、来源可信度综合评分，低分不进入深度分析 | ✅ | `app/services/scoring.py`（`scoring_v1`） |
| FR-ANA-05 | 可重跑：记录 `model_version`/`prompt_version`，支持换模型或提示词后批量重跑与对比 | 🟡 | 字段已落库、评估批次对比已支持；批量重跑入口与人工金标待补 |

## 评分模型（`scoring_v1`）

- 综合分 = `0.45 × 重要性 + 0.30 × 新颖度 + 0.25 × 可信度`，四舍五入保留两位小数。
- 可信度按来源等级基准：T1=95、T2=75、T3=55、T4=45；同事件 ≥2 个独立 T1/T2 来源 +5；仅 T3/T4 无一手佐证时上限 60。
- 阈值：
  - `< 40`：reject，仅存元数据，不做深度分析；
  - `40~59`：metadata_only，展示但不做实体/知识沉淀；
  - `60~74`：standard，完整分析 + 实体/主题 + 知识入库 + 日报候选；
  - `≥ 75`：featured，重点推荐 + 知识沉淀 + 订阅推送候选。

## 流水线

1. 读取 `raw_documents` 与正文快照（超过 `analyst_max_content_chars=12000` 截断）。
2. 小模型粗筛（前 1500 字，质量分下限 30），低分跳过深度分析。
3. 深度分析：分类、摘要、要点+证据、重要性/新颖度评分。
4. 分块（800 字，重叠 100）+ Embedding（1024 维）+ jieba 分词写 `article_chunks.tsv`。
5. L4 多 chunk 相似度判重，命中写 `articles.duplicate_of` 并审计到 `agent_steps`。
6. 综合分 ≥ 60 抽取实体与关系；写入 `articles`、`article_chunks`、`entities`、`article_entities`、`entity_relations`。

## 验收与测试

- 单元：`test_analyst_utils.py`、`test_scoring.py`、`test_l4_dedup.py`、`test_evaluation.py`。
- 集成：`tests/integration/test_analyst_db.py`、`test_quality_baseline_db.py`。
- 真实模型：`scripts/smoke_analyst.py`（run 29 实测 4/4 analyzed、11,348 tokens、证据编造 4 条被丢弃）。
