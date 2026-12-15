"""分析相关 Celery 任务（analyze 队列）：对待处理的 raw_documents 批量执行 Analyst 流水线。"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from app.core.config import get_settings
from app.db.models import AgentRun
from app.db.session import SessionLocal
from app.services.runs import create_run, execute_run
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.tasks.analyze.analyze_pending", bind=True, max_retries=1)
def analyze_pending(self, limit: int | None = None) -> dict:
    settings = get_settings()
    batch = int(limit or settings.analyst_batch_limit)
    with SessionLocal() as db:
        run = create_run(db, goal=f"分析待处理资讯，最多 {batch} 条", trigger_type="schedule", settings=settings)
        run_id = run.id
    try:
        status = execute_run(run_id)
    except Exception as exc:  # noqa: BLE001
        logger.exception("分析任务 %s 失败", run_id)
        with SessionLocal() as db:
            run = db.get(AgentRun, run_id)
            if run is not None and run.status not in ("cancelled", "succeeded"):
                run.status = "failed"
                run.error = f"{type(exc).__name__}: {exc}"[:2000]
                run.finished_at = datetime.now(UTC)
                db.commit()
        return {"run_id": run_id, "status": "failed", "error": str(exc)[:300]}
    return {"run_id": run_id, "status": status}
