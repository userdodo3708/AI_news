# 008 P1 质量基线：信源样本、评估金标、多 chunk 判重、实体向量合并与话题发现

- 关联：`/changes/completed/007-p1-quality-baseline/`；需求 FR-COL-01/02、FR-ANA-05、FR-KB-01、NFR-QUAL-01、NFR-TEST-01、NFR-REL-01；TD-17、TD-D07/D25、TD-10、TD-D01/D03/D21
- 时间：2026-12-17

## 背景与目标

上线前质量基线收口：站点解析可回归、政策源解析校准、评估支持人工金标、L4 判重覆盖多 chunk、实体合并与候选话题更可靠、阈值可校准。

## 技术方案

1. **采集解析**：
   - `backend/tests/fixtures/sources/` 18 源最小样本 + `test_source_fixtures.py`（28 例参数化用例）：RSS/Atom/GitHub JSON/HTML、GBK 编码、分页、JS 壳页渲染与降级；
   - `app/collectors/html_extract.py`：站点选择器 CSS→XPath、编码兜底、OG/JSON-LD 元数据、query/path 分页；
   - `app/collectors/render.py` + `fetch_playwright`：缺浏览器降级 HTTP 并标记；
   - `source_healthcheck.py` 增加结构指纹/`structure_changed`/Playwright 分支；政策源选择器/标题粒度/编码/分页按样本校准。
2. **评估**：`eval_cases.label_source/labeled_by/labeled_at`（`schema.sql` + Alembic `0003_eval_label_source`）；`scripts/eval_labels.py` 导出/回填/`--promote`/统计；`eval_regression.py --seed-limit` 按信源轮转扩量、`--label-source auto`（有金标优先 human）。
3. **L4 判重**：`pipeline/dedup.multi_chunk_similarity` + Analyst 多 chunk 最大/质心相似度判重，审计写 `agent_steps`。
4. **实体合并**：Knowledge 实体向量候选（≥0.92）+ LLM 确认合并；高置信（≥0.97）无 LLM 可自动合并；`merged_into` + `external_ids.merges` 审计。
5. **话题发现**：`services/topic_discovery.py`（BERTopic 优先、TF-IDF 回退）+ `knowledge.discover_topics` + Beat `discover-topics` 02:30。
6. **阈值校准**：`scripts/calibrate_thresholds.py` 扫描 L4/事件归并阈值，样本不足带 warning。

## 影响分析

- 迁移：`0003_eval_label_source`（新增列、CHECK、索引）。
- 调度：Beat 新增 `discover-topics`（02:30）。
- 配置：`topic_cluster_*`、`entity_merge_*`、`simhash_*`、`L4_DUPLICATE_THRESHOLD`、`event_*`。
- 依赖：`collector` extra 的 playwright（可选、降级）；`trend` extra 的 bertopic（可选、回退）。

## 验证证据

- 全量 **321 passed（304 单元 + 17 DB 集成）**、ruff 通过；实库已应用迁移 `0003`。
- CI run `50065857290` 常规 4 job success（commit `ad7e137`）。

## 遗留

- 人工金标复核与 `--promote`（TD-10 余项）；阈值校准结论需人工确认后再调整默认值；真实模型冒烟需 Secrets。
