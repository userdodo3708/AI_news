# 007 P1 质量基线（p1-quality-baseline）

- 状态：✅ 已完成
- 日期：2026-12-17
- 关联：`docs/changes/008-p1-quality-baseline.md`、`docs/decisions/ADR-004-four-level-dedup.md`、`ADR-011-eval-batch-gate.md`；TD-17、TD-D07、TD-D25、TD-10、TD-D01、TD-D03、TD-D21

## Proposal

补齐上线前质量基线：每信源验收样本与 Playwright 降级、政策源解析校准、评估金标流程与扩量、L4 多 chunk 判重、实体向量+LLM 合并、BERTopic/TF-IDF 候选话题发现、阈值校准脚本。

## Design

- 采集解析：`tests/fixtures/sources/`（18 源）+ `test_source_fixtures.py`；`html_extract.py`（站点选择器、编码兜底、OG/JSON-LD、分页）；`render.py` + `fetch_playwright` 降级；`source_healthcheck.py` 结构指纹/`structure_changed`。
- 评估：`eval_cases.label_source/labeled_by/labeled_at`（Alembic `0003`）；`scripts/eval_labels.py` 导出/导入/`--promote`/统计；`eval_regression.py --seed-limit` 与 `--label-source auto`。
- 判重：`pipeline.dedup.multi_chunk_similarity` + Analyst 多 chunk 判重审计。
- 实体：向量候选（≥0.92）+ LLM 确认合并；`merged_into` + `external_ids.merges`。
- 话题：`services/topic_discovery.py`（BERTopic 优先 / TF-IDF 回退）+ `knowledge.discover_topics` + Beat 02:30。
- 校准：`scripts/calibrate_thresholds.py`。

## Tasks

| 任务 | 状态 |
|---|---|
| 18 源 fixtures 与解析校准 | ✅ |
| 评估标注工具与扩量 | ✅ |
| L4 多 chunk、实体向量合并、话题发现 | ✅ |
| 阈值校准脚本 | ✅ |

## Test Plan / 结果

- 全量 321 passed（304 单元 + 17 DB）；ruff 通过；实库迁移 `0003` 已应用。
- CI run `50065857290`（commit `ad7e137`）4 常规 job success。
- 文档同步：RTM v3.9（✅ 76 / 🟡 18 / ⬜ 1）。

## 遗留

- 人工金标复核与 `--promote`（TD-10 余项）；阈值校准结论人工确认；真实模型冒烟需 Secrets。
