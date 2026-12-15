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
        "app.workers.tasks.report",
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
    # Beat 调度表（DEVELOPMENT_PLAN §8.3）：到期信源派发（每 5 分钟）+ 每日简报（07:30）
    beat_schedule={
        "dispatch-due-sources": {
            "task": "app.workers.tasks.collect.dispatch_due_sources",
            "schedule": 300.0,
        },
        "daily-brief": {
            "task": "app.workers.tasks.report.generate_daily_report",
            "schedule": crontab(hour=7, minute=30),
        },
    },
)
