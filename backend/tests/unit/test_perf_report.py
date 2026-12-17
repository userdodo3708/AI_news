"""性能统计脚本测试（纯函数，无数据库/网络）：分位数、目标判定、按日聚合与文本输出。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.services.perf import (
    EndToEndSample,
    RunSample,
    build_report,
    evaluate_target,
    format_report_text,
    latency_minutes,
    percentile,
    summarize,
)


def test_percentile_linear_interpolation():
    values = [10.0, 20.0, 30.0, 40.0]
    assert percentile(values, 0.50) == 25.0
    assert percentile(values, 0.95) == pytest.approx(38.5)
    assert percentile(values, 0.0) == 10.0
    assert percentile(values, 1.0) == 40.0
    assert percentile([7.0], 0.95) == 7.0
    assert percentile([3.0, 1.0, 2.0], 0.5) == 2.0


def test_percentile_rejects_bad_input():
    with pytest.raises(ValueError):
        percentile([], 0.5)
    with pytest.raises(ValueError):
        percentile([1.0], 1.5)


def test_summarize_empty_and_values():
    empty = summarize([])
    assert empty["count"] == 0 and empty["p95"] is None
    summary = summarize([1.0, 2.0, 3.0, 4.0, 5.0])
    assert summary["count"] == 5
    assert summary["p50"] == 3.0
    assert summary["p95"] == pytest.approx(4.8)
    assert summary["max"] == 5.0


def test_latency_minutes_and_negative_is_invalid():
    start = datetime(2026, 12, 16, 1, 0, tzinfo=UTC)
    assert latency_minutes(start, start + timedelta(minutes=2.5)) == pytest.approx(2.5)
    assert latency_minutes(start, start - timedelta(minutes=1)) is None
    # 无时区时间按 UTC 处理
    naive_start = datetime(2026, 12, 16, 1, 0)
    assert latency_minutes(naive_start, naive_start + timedelta(minutes=1)) == pytest.approx(1.0)


def test_evaluate_target_conclusions():
    no_data = evaluate_target(summarize([]))
    assert no_data["conclusion"] == "no_data" and no_data["meets_target"] is None

    few = evaluate_target(summarize([5.0, 6.0]), min_samples=100)
    assert few["conclusion"] == "insufficient_samples"
    assert few["meets_target"] is True and few["sufficient_samples"] is False

    enough_ok = evaluate_target(summarize([10.0] * 100), target_minutes=15.0, min_samples=100)
    assert enough_ok["conclusion"] == "pass" and enough_ok["meets_target"] is True

    enough_fail = evaluate_target(summarize([60.0] * 100), target_minutes=15.0, min_samples=100)
    assert enough_fail["conclusion"] == "fail" and enough_fail["meets_target"] is False


def test_build_report_groups_by_local_day_and_excludes_invalid():
    tz = "Asia/Shanghai"
    base = datetime(2026, 12, 15, 23, 50, tzinfo=UTC)  # 本地 2026-12-16 07:50
    samples = [
        EndToEndSample(article_id=1, fetched_at=base, analyzed_at=base + timedelta(minutes=5)),
        EndToEndSample(article_id=2, fetched_at=base, analyzed_at=base + timedelta(minutes=10)),
        EndToEndSample(article_id=3, fetched_at=base, analyzed_at=base - timedelta(minutes=1)),  # 倒挂 → 排除
        # 本地 2026-12-17 00:10（UTC 2026-12-16 16:10）
        EndToEndSample(
            article_id=4,
            fetched_at=datetime(2026, 12, 16, 15, 55, tzinfo=UTC),
            analyzed_at=datetime(2026, 12, 16, 16, 10, tzinfo=UTC),
        ),
    ]
    runs = [
        RunSample(run_id=10, started_at=base, finished_at=base + timedelta(minutes=3)),
        RunSample(run_id=11, started_at=base, finished_at=base + timedelta(minutes=2)),
    ]
    report = build_report(samples, runs, tz_name=tz, target_minutes=15.0, min_samples=3, slowest=2)

    e2e = report["end_to_end_minutes"]
    assert e2e["count"] == 3
    assert e2e["invalid_excluded"] == 1
    assert e2e["max"] == 15.0
    assert e2e["meets_target"] is True
    assert e2e["conclusion"] == "pass"
    assert [day["date"] for day in report["by_day"]] == ["2026-12-16", "2026-12-17"]
    assert report["by_day"][0]["count"] == 2
    assert report["by_day"][1]["count"] == 1
    assert report["agent_runs_minutes"]["count"] == 2
    assert [item["article_id"] for item in report["slowest_articles"]] == [4, 2]


def test_format_report_text_mentions_definition_and_conclusion():
    base = datetime(2026, 12, 16, 1, 0, tzinfo=UTC)
    samples = [EndToEndSample(article_id=1, fetched_at=base, analyzed_at=base + timedelta(minutes=4))]
    report = build_report(samples, [], target_minutes=15.0, min_samples=100)
    text = format_report_text(report, scope_label="最近 30 天")
    assert "NFR-PERF-01" in text
    assert "analyzed_at" in text and "fetched_at" in text
    assert "样本不足" in text
    assert "最近 30 天" in text
    assert "Agent 运行耗时（succeeded）：无样本" in text
