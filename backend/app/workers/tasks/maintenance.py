"""维护类 Celery 任务（maintenance 队列）：按保留期清理内部快照（TD-D11）。"""

from __future__ import annotations

import logging

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.maintenance import cleanup_snapshots
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.tasks.maintenance.cleanup_snapshots", bind=True, max_retries=1)
def cleanup_snapshots_task(self, dry_run: bool = False, limit: int = 500) -> dict:
    settings = get_settings()
    with SessionLocal() as db:
        result = cleanup_snapshots(db, settings, dry_run=dry_run, limit=limit)
    logger.info(
        "cleanup_snapshots：dry_run=%s candidates=%s deleted=%s failed=%s",
        dry_run,
        result.get("candidates"),
        result.get("deleted"),
        result.get("failed"),
    )
    return result
