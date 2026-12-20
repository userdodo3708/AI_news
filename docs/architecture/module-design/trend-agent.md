# 模块设计：Trend Agent（指标、信号与解读）

> 代码：`backend/app/agents/trend.py`、`backend/app/services/heat.py`、`backend/app/services/trends.py`、`backend/app/collectors/external.py`、`backend/app/prompts/trend.py`。

## 1. 动作

| action | 调度 | 说明 |
|---|---|---|
| `capture_signals` | Beat 01:30 | 采集 GitHub stars/forks、HN points/comments 写 `external_signals` |
| `compute_metrics` | Beat 00:30（回溯重算 14 天） | 计算 `topic_metrics_daily` / `entity_metrics_daily` |
| `detect_signals` | Beat 01:00 | 生成 `trend_signals`（emerging/surging/declining/co_occurrence）并做证据化解读 |
| `weekly_trends` | Beat 周一 07:00 | 周趋势汇总，供周报使用 |

## 2. 指标计算

- 以事件为单位：统计近 7 天窗口内每个主题/实体涉及的 `event_count`、`article_count`、`source_count`、来源权重和（`source_weighted`）、`github_stars_delta`、`discussion_count`。
- 热度公式（`heat_v1`）：

```text
heat = 12·ln(1 + event_count)
     + 15·Σ(source_weight)
     + 4·ln(1 + github_stars_delta_7d / 100)
     + 2·ln(1 + discussion_count_7d / 100)
```

- 写入 `heat_score`、`growth_rate_7d`（(当前 − 7 天前) / 7 天前，基期为 0 时 NULL）、`heat_formula_version="heat_v1"`，主键 upsert 可重算。
- 缺失外部信号分量时计 0 并在字段中体现，不写推测值。

## 3. 信号检测

| 类型 | 判定（默认参数） |
|---|---|
| emerging | 近 7 天事件数 ≥ `trend_emerging_min_events=3`，且此前 30 天事件数低于阈值 |
| surging | 7 日增长率 ≥ 100%（`trend_surge_growth=1.0`），有 T1/T2 一手来源，可结合 z-score |
| declining | 连续 3 天增长率 ≤ -40%（`trend_decline_growth=-0.4`） |
| co_occurrence | 两个主题/实体共现事件数 ≥ 3 且 lift ≥ 1.5 |

- `detector_version="detector_v1"` 随信号落库。
- `evidence` 必填（文章 ID 列表）；后续 `_explain` 用强模型生成解读，并要求引用 `[article_id]`；证据不足时输出「证据不足，不作判断」，不得无出处下结论。

## 4. 外部信号

- 仅对 URL 能识别出 GitHub 仓库、HN item、Hugging Face 模型页或 Reddit 帖子的已分析文章采集：
  - GitHub：`github_stars`、`github_forks`（`api.github.com/repos/{owner}/{repo}`）
  - Hacker News：`hn_points`、`hn_comments`（Firebase item API）
  - Hugging Face：`hf_likes`、`hf_downloads`（`huggingface.co/api/models/{owner}/{repo}`，跳过 papers/blog/datasets/spaces 等保留路径）
  - Reddit：`reddit_score`、`reddit_comments`（`/r/{sub}/comments/{id}.json?limit=1`）
- 同一 `(article, signal_type)` 在 `external_signal_min_interval_hours=24` 内不重复采集；超时 `external_signal_timeout_seconds=10`。
- 讨论量口径（`heat_v1` d 项）：`hn_points + hn_comments + reddit_score + reddit_comments + hf_likes`；star 增速仅用 `github_stars`。
- 失败逐条记录，不影响其他条目。

## 5. 前端与 API

- `GET /api/v1/trends/overview`（概览与热门）、`/signals`、`/metrics/topics`、`/metrics/entities`。
- 前端 `/trends`：统计卡片、ECharts 主题热度曲线、信号表（含证据解读）。

## 6. 测试

- 单元：`test_heat.py`、`test_trend_utils.py`、`test_external_signals.py`。
- 集成：`test_phase2_db.py`（指标行、信号与 evidence）。
