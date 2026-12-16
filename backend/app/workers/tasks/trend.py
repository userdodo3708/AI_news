"""趋势相关 Celery 任务（trend 队列）：外部信号、每日指标、信号检测与周度趋势。"""

from __future__ import annotations

from app.workers.celery_app import celery_app
from app.workers.tasks.common import execute_goal


@celery_app.task(name="app.workers.tasks.trend.capture_external_signals", bind=True, max_retries=1)
def capture_external_signals(self, limit: int | None = None) -> dict:
    return execute_goal(f"趋势外部信号采集（GitHub/HN），最多 {int(limit or 50)} 条")


@celery_app.task(name="app.workers.tasks.trend.compute_daily_metrics", bind=True, max_retries=1)
def compute_daily_metrics(self) -> dict:
    return execute_goal("计算每日趋势指标并回溯重算")


@celery_app.task(name="app.workers.tasks.trend.detect_daily_trends", bind=True, max_retries=1)
def detect_daily_trends(self) -> dict:
    return execute_goal("检测趋势信号")


@celery_app.task(name="app.workers.tasks.trend.weekly_trends", bind=True, max_retries=1)
def weekly_trends(self) -> dict:
    return execute_goal("分析上周趋势")
