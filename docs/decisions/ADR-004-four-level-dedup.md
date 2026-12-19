# ADR-004：四级去重（URL/内容哈希/SimHash/向量）与多 chunk 判重

- 状态：Accepted（L4 多 chunk 升级 2026-12-17）
- 日期：2026-12-14；修订 2026-12-17
- 关联：FR-COL-03、FR-ANA-05、FR-QA-04、关键设计决策 5、TD-D01（已关闭）

## 背景

多源转载、同一 URL 追踪参数差异、稍作改写的近重复与跨语言改写都需要识别。单纯 URL 去重覆盖不足，单纯向量去重成本高且可能误杀同事件不同角度的文章。

## 决策

分级去重，前三级在采集阶段、第四级在分析阶段：

| 级别 | 规则 | 落库/行为 |
|---|---|---|
| L1 URL 规范化 | 去追踪参数、统一 https、去尾斜杠、小写 host → sha256 | `raw_documents.url_hash` 唯一，冲突跳过 |
| L2 内容哈希 | 正文规范化 sha256 | 命中保留 `raw_documents` 记录用于审计（Q14），标 `raw_meta.dedup`，跳过分析，不计 `items_new` |
| L3 SimHash | 64 位，汉明距离 ≤ 3（`simhash_max_distance`），仅 7 天内比较 | 同上标记重复 |
| L4 向量相似度 | 对多 chunk 计算最大相似度/质心，余弦 ≥ 0.95（`L4_DUPLICATE_THRESHOLD`） | 写 `articles.duplicate_of`，不写 chunks；审计到 `agent_steps` |

L4 由「首 chunk 相似度」升级为「多 chunk 最大相似度」以覆盖首段不同但主体内容相同的转载（2026-12-17）。

## 取舍

- 阈值偏保守（0.95），宁可漏判也不误杀；用 `scripts/calibrate_thresholds.py` 在真实样本上扫描后再人工调整。
- 事件归并与 L4 分离：同事件允许不同角度的多篇文章并存，事件层面合并计数。

## 验证

`tests/unit/test_url.py`、`test_collector.py`、`test_l4_dedup.py`、`tests/integration/test_collector_db.py`、`test_analyst_db.py`、`test_quality_baseline_db.py`。
