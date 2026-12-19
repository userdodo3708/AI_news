# API：趋势

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/v1/trends/overview` | 公开读 | 概览：最新指标日、热门主题/实体、信号计数 |
| GET | `/api/v1/trends/signals` | 公开读 | 趋势信号列表（`trend_type`、`topic_id`、`entity_id`、`limit`） |
| GET | `/api/v1/trends/metrics/topics` | 公开读 | 主题每日指标时间序列（`topic_id` 或 slug、`days`） |
| GET | `/api/v1/trends/metrics/entities` | 公开读 | 实体每日指标时间序列 |

## 信号字段

`id/trend_type/topic_id/topic_name/entity_id/entity_name/period_start/period_end/strength/explanation/evidence/detector_version/created_at`

- `trend_type ∈ emerging|surging|declining|co_occurrence`
- `evidence` 为文章 ID 列表（非空）；`explanation` 中引用证据编号；证据不足时明确写「证据不足，不作判断」。

## 指标字段

`metric_date/event_count/article_count/weighted_score/source_count/github_stars_delta/discussion_count/heat_score/growth_rate_7d/heat_formula_version`

`heat_formula_version` 当前为 `heat_v1`；`detector_version` 当前为 `detector_v1`。

## 前端

`/trends` 页面：概览统计、主题选择与 ECharts 热度曲线、信号表（周期、强度、证据解读）。
