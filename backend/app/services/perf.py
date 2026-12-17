"""性能统计（NFR-PERF-01 / DEVELOPMENT_PLAN §12.3）：端到端延迟口径与分位数计算。

口径（heat 无关，仅性能）：
- 端到端延迟「采集→可检索」：每篇文章 `articles.analyzed_at - raw_documents.fetched_at`
  （分析流程内同步完成分块、向量化与入库，`analyzed_at` 即进入可检索状态的时刻；
  仅统计 `status IN ('analyzed','reviewed')` 且 `duplicate_of IS NULL` 的文章）。
- Agent 运行耗时：`agent_runs.finished_at - agent_runs.started_at`（`status='succeeded'`）。
- 分位数采用线性插值（与 PostgreSQL `percentile_cont` 一致）。

纯函数，不依赖数据库与网络，便于单测；由 `scripts/perf_report.py` 调用。
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from statistics import mean
from typing import Any
from zoneinfo import ZoneInfo

E2E_DEFINITION = "articles.analyzed_at - raw_documents.fetched_at（status IN ('analyzed','reviewed') 且 duplicate_of IS NULL）"
RUN_DEFINITION = "agent_runs.finished_at - agent_runs.started_at（status = 'succeeded'）"


@dataclass(frozen=True)
class EndToEndSample:
    article_id: int
    fetched_at: datetime
    analyzed_at: datetime


@dataclass(frozen=True)
class RunSample:
    run_id: int
    started_at: datetime
    finished_at: datetime


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def latency_minutes(start: datetime, end: datetime) -> float | None:
    """返回 end - start 的分钟数；时间倒挂（end < start）返回 None 视为无效样本。"""
    seconds = (_aware(end) - _aware(start)).total_seconds()
    if seconds < 0:
        return None
    return seconds / 60.0


def percentile(values: Sequence[float], q: float) -> float:
    """线性插值分位数（q ∈ [0, 1]），与 numpy/PostgreSQL percentile_cont 口径一致。"""
    if not values:
        raise ValueError("values 不能为空")
    if not 0.0 <= q <= 1.0:
        raise ValueError("q 必须在 [0, 1] 内")
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return ordered[0]
    pos = q * (len(ordered) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    frac = pos - lo
    return ordered[lo] + (ordered[hi] - ordered[lo]) * frac


def summarize(values: Iterable[float], *, digits: int = 2) -> dict[str, Any]:
    """延迟样本汇总：count / p50 / p95 / p99 / mean / min / max。"""
    vals = [float(v) for v in values]
    if not vals:
        return {"count": 0, "p50": None, "p95": None, "p99": None, "mean": None, "min": None, "max": None}
    return {
        "count": len(vals),
        "p50": round(percentile(vals, 0.50), digits),
        "p95": round(percentile(vals, 0.95), digits),
        "p99": round(percentile(vals, 0.99), digits),
        "mean": round(mean(vals), digits),
        "min": round(min(vals), digits),
        "max": round(max(vals), digits),
    }


def evaluate_target(
    summary: dict[str, Any],
    *,
    target_minutes: float = 15.0,
    min_samples: int = 100,
) -> dict[str, Any]:
    """按目标阈值判定结论：

    - no_data：无样本
    - insufficient_samples：样本数 < min_samples，仅输出观测值，不下达标结论
    - pass / fail：样本充足时 P95 ≤ target_minutes 为 pass
    """
    count = int(summary.get("count") or 0)
    p95 = summary.get("p95")
    if count == 0 or p95 is None:
        return {
            "meets_target": None,
            "sufficient_samples": False,
            "conclusion": "no_data",
            "target_minutes": target_minutes,
            "min_samples": min_samples,
        }
    meets = float(p95) <= float(target_minutes)
    sufficient = count >= min_samples
    conclusion = ("pass" if meets else "fail") if sufficient else "insufficient_samples"
    return {
        "meets_target": meets,
        "sufficient_samples": sufficient,
        "conclusion": conclusion,
        "target_minutes": target_minutes,
        "min_samples": min_samples,
    }


def _day_key(dt: datetime, tz: ZoneInfo) -> str:
    return _aware(dt).astimezone(tz).date().isoformat()


def build_report(
    e2e_samples: Sequence[EndToEndSample],
    run_samples: Sequence[RunSample] = (),
    *,
    tz_name: str = "Asia/Shanghai",
    target_minutes: float = 15.0,
    min_samples: int = 100,
    slowest: int = 5,
) -> dict[str, Any]:
    """根据样本构造统计报告（纯函数；时间筛选由调用方完成）。"""
    tz = ZoneInfo(tz_name)
    e2e_values: list[float] = []
    by_day: dict[str, list[float]] = {}
    slowest_items: list[dict[str, Any]] = []
    invalid = 0
    for sample in e2e_samples:
        minutes = latency_minutes(sample.fetched_at, sample.analyzed_at)
        if minutes is None:
            invalid += 1
            continue
        e2e_values.append(minutes)
        day = _day_key(sample.analyzed_at, tz)
        by_day.setdefault(day, []).append(minutes)
        slowest_items.append(
            {
                "article_id": int(sample.article_id),
                "fetched_at": _aware(sample.fetched_at).isoformat(),
                "analyzed_at": _aware(sample.analyzed_at).isoformat(),
                "latency_minutes": round(minutes, 2),
            }
        )

    e2e_summary = summarize(e2e_values)
    evaluation = evaluate_target(e2e_summary, target_minutes=target_minutes, min_samples=min_samples)
    daily = [
        {"date": day, **summarize(values)}
        for day, values in sorted(by_day.items())
    ]
    slowest_items.sort(key=lambda item: item["latency_minutes"], reverse=True)

    run_values: list[float] = []
    run_invalid = 0
    for run in run_samples:
        minutes = latency_minutes(run.started_at, run.finished_at)
        if minutes is None:
            run_invalid += 1
            continue
        run_values.append(minutes)

    return {
        "definition": {"end_to_end": E2E_DEFINITION, "agent_run": RUN_DEFINITION},
        "end_to_end_minutes": {
            **e2e_summary,
            **evaluation,
            "invalid_excluded": invalid,
        },
        "by_day": daily,
        "agent_runs_minutes": {**summarize(run_values), "invalid_excluded": run_invalid},
        "slowest_articles": slowest_items[: max(0, slowest)],
    }


def format_report_text(report: dict[str, Any], *, scope_label: str = "") -> str:
    """人类可读的文本报告。"""
    e2e = report["end_to_end_minutes"]
    conclusion_label = {
        "no_data": "无数据",
        "insufficient_samples": "样本不足，仅输出观测值",
        "pass": "达标",
        "fail": "未达标",
    }
    conclusion = conclusion_label.get(e2e.get("conclusion"), str(e2e.get("conclusion")))
    lines = [
        "== NFR-PERF-01 流水线端到端延迟统计 ==",
        f"口径：{report['definition']['end_to_end']}",
    ]
    if scope_label:
        lines.append(f"范围：{scope_label}")
    if e2e["count"] == 0:
        lines.append("样本数：0（无可统计文章）")
    else:
        lines.extend(
            [
                f"样本数：{e2e['count']}（无效样本已排除 {e2e['invalid_excluded']} 条）",
                (
                    f"P50 = {e2e['p50']} 分钟 | P95 = {e2e['p95']} 分钟 | P99 = {e2e['p99']} 分钟 | "
                    f"均值 = {e2e['mean']} 分钟 | 最大 = {e2e['max']} 分钟"
                ),
                (
                    f"目标：P95 ≤ {e2e['target_minutes']} 分钟 → {conclusion}"
                    f"（meets_target={e2e['meets_target']}，样本充足门槛 {e2e['min_samples']} 条，"
                    f"当前 {e2e['count']} 条）"
                ),
            ]
        )
    if report["by_day"]:
        lines.append("按日（analyzed_at 所在本地日期）：")
        for day in report["by_day"]:
            lines.append(
                f"  {day['date']} | n={day['count']} | P50={day['p50']} | P95={day['p95']} | P99={day['p99']} | max={day['max']} 分钟"
            )
    runs = report["agent_runs_minutes"]
    if runs["count"]:
        lines.append(
            f"Agent 运行耗时（succeeded）：n={runs['count']} | P50={runs['p50']} | P95={runs['p95']} | "
            f"P99={runs['p99']} | max={runs['max']} 分钟（无效排除 {runs['invalid_excluded']}）"
        )
    else:
        lines.append("Agent 运行耗时（succeeded）：无样本")
    if report["slowest_articles"]:
        lines.append("最慢文章：")
        for item in report["slowest_articles"]:
            lines.append(
                f"  article {item['article_id']} | {item['latency_minutes']} 分钟 | "
                f"fetched={item['fetched_at']} analyzed={item['analyzed_at']}"
            )
    return "\n".join(lines)
