# 003 Trend Agent：外部信号、每日热度指标、四类信号与证据化解读

- 关联：`/changes/completed/003-phase2-knowledge-trend/`；需求 FR-TRD-01~04、NFR-TRACE-01/04；ADR-002、ADR-005
- 时间：2026-12-16

## 背景与目标

回答「本周什么在升温/衰退」：按主题与实体计算版本化每日热度，识别新兴/飙升/衰退/共现信号，所有结论附证据文章。

## 技术方案

1. **外部信号**：`collectors/external.py` 从已分析文章 URL 识别 GitHub 仓库 / HN item，采 stars/forks、points/comments 写 `external_signals`；同一 `(article, signal_type)` 24h 内不重复；失败逐条记录。
2. **指标**：`agents/trend.py::compute_metrics` 按 7 天窗口统计 `event_count/article_count/source_count/source_weighted/github_stars_delta/discussion_count`；`heat_v1` 计算并 upsert `topic_metrics_daily` / `entity_metrics_daily`；`growth_rate_7d`。
3. **信号**：`services/trends.py` 规则判定 emerging（≥3 事件且前期低）、surging（增长 ≥100% + 一手来源 + z-score）、declining（连续 3 天 ≤ -40%）、co_occurrence（≥3 次且 lift ≥1.5）；写 `trend_signals`（`evidence` 必填、`detector_version`）。
4. **解读**：强模型对信号生成说明，要求引用 `[article_id]`；`_explain` 校验证据，证据不足输出「证据不足，不作判断」。
5. **周趋势**：周一 07:00 `weekly_trends` 汇总，供周报趋势章节。

## 影响分析

- 表：`external_signals`、`topic_metrics_daily`、`entity_metrics_daily`、`trend_signals`。
- 调度：`compute-daily-metrics` 00:30（回溯 14 天）、`detect-daily-trends` 01:00、`capture-external-signals` 01:30、`weekly-trends` 周一 07:00。
- 配置：`trend_*`、`HEAT_FORMULA_VERSION=heat_v1`、`DETECTOR_VERSION=detector_v1`。
- API/前端：`/api/v1/trends/*`；`/trends` 看板（概览、ECharts 曲线、信号表）。

## 验证证据

- 单元：`test_heat.py`、`test_trend_utils.py`、`test_external_signals.py`、`test_topic_discovery.py`。
- 集成：`test_phase2_db.py`（3 事件样本产出 emerging 且 evidence 非空）。
- 实测：真实库 1 天数据未达阈值（`trend_signals=0` 符合预期）；强模型解读带 `[article_id]` 引用与「证据不足，不作判断」示例（tokens 655）。

## 遗留

- 外部信号扩展 HF/Reddit（TD-D22）；指标看板与独立 span（T-16）待补。
- `NFR-TRACE-04` 标 🟡：版本已落库但系数仍为代码内 dataclass 默认值，配置化未完全。
