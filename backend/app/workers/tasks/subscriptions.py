"""订阅匹配与通知投递的 Celery 任务（subscriptions 队列/Beat）。"""

from __future__ import annotations

import logging

from app.db.session import SessionLocal
from app.services.subscriptions import deliver_pending, match_and_notify
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.tasks.subscriptions.match_subscriptions", bind=True, max_retries=1)
def match_subscriptions(self) -> dict:
    from app.workers.tasks.knowledge import enqueue_targeted_reconcile

    with SessionLocal() as db:
        result = match_and_notify(db, reconcile_trigger=enqueue_targeted_reconcile)
    logger.info("订阅匹配完成：%s", result)
    return result


@celery_app.task(name="app.workers.tasks.subscriptions.deliver_notifications", bind=True, max_retries=1)
def deliver_notifications(self) -> dict:
    with SessionLocal() as db:
        result = deliver_pending(db)
    logger.info("通知投递完成：%s", result)
    return result
