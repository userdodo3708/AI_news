# ADR-002：以事件为计数单位与热度公式版本化

- 状态：Accepted
- 日期：2026-12-14（指标实现 2026-12-16）
- 关联：FR-KB-02、FR-TRD-01~04、NFR-TRACE-01、NFR-TRACE-04、关键设计决策 1/2

## 背景

同一事件常被大量媒体转载，若按文章计数会放大热度并造成趋势失真。同时热度系数属于经验参数，上线后需依据数据校准；若系数写死在统计逻辑中且不落版本，历史指标无法解释或重算。

## 决策

1. 文章先经事件归并（Knowledge Agent：7 天窗口、余弦 ≥ 0.85 且标题/实体重叠满足条件），归并后以 `events` 为单位统计热度；同事件有 T1/T2 时为 `corroborated`，仅 T3/T4 为 `unverified`。
2. 每日指标 `topic_metrics_daily` / `entity_metrics_daily` 采用版本化公式：

```text
heat = a·ln(1+事件数) + b·Σ来源权重 + c·ln(1+star 增速 7d/100) + d·ln(1+讨论量 7d/100)
heat_v1: a=12, b=15, c=4, d=2
```

3. `heat_formula_version` 随每行指标落库；信号检测规则版本写入 `trend_signals.detector_version`（`detector_v1`）。
4. 系数与版本在 `app/services/heat.py`、`app/core/config.py`、`GET /api/v1/meta/heat` 暴露；修改系数必须递增版本号并记录变更/ADR。
5. 无外部信号时对应分量记 0，不推测；信号 `evidence` 必填、解读须引用 `[article_id]`。

## 影响

- 趋势重算（回溯 14 天）按主键 upsert，幂等。
- 评估与校准可用 `scripts/calibrate_thresholds.py` 对事件归并阈值做扫描。
- 历史指标保留旧版本号，不应被新公式静默覆盖而不留版本信息。

## 验证

`tests/unit/test_heat.py`、`test_trend_utils.py`、`tests/integration/test_phase2_db.py`。
