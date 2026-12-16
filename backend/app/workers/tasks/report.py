"""报告相关 Celery 任务（report 队列）：每个交易日 07:30 触发每日简报。

简报生成后进入 reviewing，由人工审核发布（DEVELOPMENT_PLAN §8.3 / §6.2.6）。
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from app.core.config import get_settings
from app.db.models import AgentRun
from app.db.session import SessionLocal
from app.services.runs import create_run, execute_run
from app.workers.celery_app import celery_app
from app.workers.tasks.common import execute_goal

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.tasks.report.generate_daily_report", bind=True, max_retries=1)
def generate_daily_report(self) -> dict:
    settings = get_settings()
    with SessionLocal() as db:
        run = create_run(db, goal="生成每日简报", trigger_type="schedule", settings=settings)
        run_id = run.id
    try:
        status = execute_run(run_id)
    except Exception as exc:  # noqa: BLE001
        logger.exception("每日简报任务 %s 失败", run_id)
        with SessionLocal() as db:
            run = db.get(AgentRun, run_id)
            if run is not None and run.status not in ("cancelled", "succeeded"):
                run.status = "failed"
                run.error = f"{type(exc).__name__}: {exc}"[:2000]
                run.finished_at = datetime.now(UTC)
                db.commit()
        return {"run_id": run_id, "status": "failed", "error": str(exc)[:300]}
    return {"run_id": run_id, "status": status}


@celery_app.task(name="app.workers.tasks.report.generate_weekly_report", bind=True, max_retries=1)
def generate_weekly_report(self) -> dict:
    """每周一生成上周周报（含趋势信号与知识条目），进入人工审核。"""
    return execute_goal("生成上周周报")
