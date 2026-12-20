"""Celery 应用配置（队列划分见 DEVELOPMENT_PLAN §8.1）。

阶段 0 仅提供队列与通用配置；具体任务与 Beat 调度表随对应里程碑在 app/workers/tasks/ 中接入。
"""

from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "ai_radar",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=[
        "app.workers.tasks.orchestration",
        "app.workers.tasks.collect",
        "app.workers.tasks.analyze",
        "app.workers.tasks.knowledge",
        "app.workers.tasks.trend",
        "app.workers.tasks.report",
        "app.workers.tasks.subscriptions",
        "app.workers.tasks.maintenance",
    ],
)

celery_app.conf.update(
    timezone=settings.app_timezone,  # Q15：Asia/Shanghai
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_default_queue="orchestration",
    task_routes={
        "app.workers.tasks.orchestration.*": {"queue": "orchestration"},
        "app.workers.tasks.collect.*": {"queue": "collect"},
        "app.workers.tasks.analyze.*": {"queue": "analyze"},
        "app.workers.tasks.knowledge.*": {"queue": "knowledge"},
        "app.workers.tasks.trend.*": {"queue": "trend"},
        "app.workers.tasks.report.*": {"queue": "report"},
        "app.workers.tasks.maintenance.*": {"queue": "maintenance"},
    },
    # Beat 调度表（DEVELOPMENT_PLAN §8.3，二期补齐知识/趋势链路）
    beat_schedule={
        "dispatch-due-sources": {
            "task": "app.workers.tasks.collect.dispatch_due_sources",
            "schedule": 300.0,
        },
        "ingest-knowledge": {
            "task": "app.workers.tasks.knowledge.ingest_pending",
            "schedule": 1800.0,
        },
        "compute-daily-metrics": {
            "task": "app.workers.tasks.trend.compute_daily_metrics",
            "schedule": crontab(hour=0, minute=30),
        },
        "detect-daily-trends": {
            "task": "app.workers.tasks.trend.detect_daily_trends",
            "schedule": crontab(hour=1, minute=0),
        },
        "capture-external-signals": {
            "task": "app.workers.tasks.trend.capture_external_signals",
            "schedule": crontab(hour=1, minute=30),
        },
        "knowledge-reconcile": {
            "task": "app.workers.tasks.knowledge.reconcile",
            "schedule": crontab(hour=3, minute=0),
        },
        "discover-topics": {
            "task": "app.workers.tasks.knowledge.discover_topics",
            "schedule": crontab(hour=2, minute=30),
        },
        "daily-brief": {
            "task": "app.workers.tasks.report.generate_daily_report",
            "schedule": crontab(hour=7, minute=30),
        },
        "weekly-trends": {
            "task": "app.workers.tasks.trend.weekly_trends",
            "schedule": crontab(day_of_week=1, hour=7, minute=0),
        },
        "weekly-report": {
            "task": "app.workers.tasks.report.generate_weekly_report",
            "schedule": crontab(day_of_week=1, hour=7, minute=30),
        },
        "match-subscriptions": {
            "task": "app.workers.tasks.subscriptions.match_subscriptions",
            "schedule": 600.0,
        },
        "deliver-notifications": {
            "task": "app.workers.tasks.subscriptions.deliver_notifications",
            "schedule": 120.0,
        },
        "cleanup-snapshots": {
            "task": "app.workers.tasks.maintenance.cleanup_snapshots",
            "schedule": crontab(hour=4, minute=0),
        },
    },
)
