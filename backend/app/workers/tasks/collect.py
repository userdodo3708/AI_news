"""采集相关 Celery 任务（collect 队列）：到点信源派发 + 单源抓取（Redis 锁防并发）。"""

from __future__ import annotations

import logging
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select

from app.collectors.service import collect_source
from app.core.config import get_settings
from app.db.models import Source
from app.db.session import SessionLocal
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _acquire_lock(source_id: int) -> Any | None:
    """同源并发锁（Redis）；Redis 不可用时返回 None（降级为无锁）。"""
    try:
        import redis

        settings = get_settings()
        client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
        lock = client.lock(f"lock:collect:{source_id}", timeout=900, blocking_timeout=0)
        if lock.acquire(blocking=False):
            return lock
        return False  # 已被其他 worker 持有
    except Exception as exc:  # noqa: BLE001
        logger.warning("获取采集锁失败（降级为无锁）: %s", exc)
        return None


def _release_lock(lock: Any) -> None:
    if lock and lock is not False:
        try:
            lock.release()
        except Exception:  # noqa: BLE001
            pass


@celery_app.task(name="app.workers.tasks.collect.dispatch_due_sources")
def dispatch_due_sources() -> dict[str, Any]:
    """扫描到期（enabled 且 last_fetched_at + 间隔 <= now）的信源并投递单源抓取任务。"""
    now = datetime.now(UTC)
    with SessionLocal() as db:
        sources = db.scalars(select(Source).where(Source.enabled.is_(True)).order_by(Source.id)).all()
        due: list[int] = []
        for s in sources:
            interval = timedelta(minutes=int(s.fetch_interval_minutes or 60))
            if s.last_fetched_at is None or s.last_fetched_at + interval <= now:
                due.append(s.id)
    for sid in due:
        collect_source_task.delay(sid)
    return {"dispatched": due, "count": len(due)}


@celery_app.task(name="app.workers.tasks.collect.collect_source", bind=True)
def collect_source_task(self, source_id: int, max_items: int | None = None) -> dict[str, Any]:
    settings = get_settings()
    lock = _acquire_lock(source_id)
    if lock is False:
        return {"source_id": source_id, "skipped": "locked"}
    try:
        with SessionLocal() as db:
            source = db.get(Source, source_id)
            if source is None:
                return {"source_id": source_id, "skipped": "not_found"}
            if not source.enabled:
                return {"source_id": source_id, "skipped": "disabled"}
            outcome = collect_source(db, source, settings=settings, max_items=max_items)
            return asdict(outcome)
    finally:
        _release_lock(lock)
