# 功能需求：趋势分析（Trend Analysis）

## 需求条目

| ID | 需求 | 状态 | 实现 |
|---|---|---|---|
| FR-TRD-01 | 按主题与实体生成每日热度指标 | ✅ | `app/agents/trend.py`、`app/services/trends.py`；`topic_metrics_daily`、`entity_metrics_daily`（Beat 00:30，回溯重算 14 天） |
| FR-TRD-02 | 热度综合事件数、来源权重、GitHub star 增速、社区讨论量 | ✅ | `app/services/heat.py`（`heat_v1`） |
| FR-TRD-03 | 发现新兴话题、异常飙升与衰退，识别实体共现与技术演进脉络 | ✅ | `trend_signals`：emerging / surging / declining / co_occurrence（Beat 01:00） |
| FR-TRD-04 | 趋势结论必须附证据文章，不允许无出处判断 | ✅ | `trend_signals.evidence` 非空；`_explain` 校验 `[article_id]` 证据，证据不足时输出「证据不足，不作判断」 |

## 热度公式（`heat_v1`）

```text
heat = 12·ln(1 + 事件数)
     + 15·Σ(来源权重)
     + 4·ln(1 + 7 天新增 star 数 / 100)
     + 2·ln(1 + 7 天讨论量 / 100)
```

- 以事件而非文章计数。
- 版本号 `heat_v1` 随指标行落库（`heat_formula_version`），检测规则版本写入 `detector_version`。
- 系数在 `HeatFormula` 与 `/api/v1/meta/heat` 暴露，变更需递增版本并记录 ADR/变更文档。

## 信号规则（当前默认）

| 信号 | 规则 |
|---|---|
| emerging | 近 7 天事件数 ≥ 3，且此前 30 天事件数低于阈值 |
| surging | 7 日增长率 ≥ 100%，且有 T1/T2 一手来源事件（可结合 z-score） |
| declining | 连续 3 天增长率 ≤ -40% |
| co_occurrence | 主题/实体在同一事件中共现 ≥ 3 次且 lift ≥ 1.5 |

## 外部信号

- 采集器：`app/collectors/external.py`，从已分析文章 URL 识别 GitHub 仓库 / HN item，写入 `external_signals`（stars/forks、points/comments）。
- 同一 `(article, signal_type)` 24 小时内不重复采集；失败逐条记录，不写推测值。
- 社区来源仅作热度信号，不单独作为事实来源。

## 验收与测试

- 单元：`test_heat.py`、`test_trend_utils.py`、`test_external_signals.py`、`test_topic_discovery.py`。
- 集成：`tests/integration/test_phase2_db.py`（3 事件样本验证 emerging 可产出且 evidence 非空）。
- 前端：`/trends`（概览 + ECharts 热度曲线 + 信号表）。
