"""编排相关 Celery 任务（orchestration 队列）。"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from app.db.models import AgentRun
from app.db.session import SessionLocal
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.tasks.orchestration.execute_agent_run", bind=True, max_retries=1)
def execute_agent_run(self, run_id: int) -> str:
    from app.services.runs import execute_run

    try:
        return execute_run(run_id)
    except Exception as exc:  # noqa: BLE001  任务级兜底：避免 run 永远停留在 running
        logger.exception("执行任务 %s 失败", run_id)
        with SessionLocal() as db:
            run = db.get(AgentRun, run_id)
            if run is not None and run.status not in ("cancelled", "succeeded"):
                run.status = "failed"
                run.error = f"{type(exc).__name__}: {exc}"[:2000]
                run.finished_at = datetime.now(UTC)
                db.commit()
        return "failed"


@celery_app.task(name="app.workers.tasks.orchestration.resume_agent_run", bind=True, max_retries=1)
def resume_agent_run(self, run_id: int, decision: str = "approve") -> str:
    from app.services.runs import resume_run

    try:
        return resume_run(run_id, decision=decision)
    except Exception as exc:  # noqa: BLE001
        logger.exception("恢复任务 %s 失败", run_id)
        with SessionLocal() as db:
            run = db.get(AgentRun, run_id)
            if run is not None and run.status not in ("cancelled", "succeeded"):
                run.status = "failed"
                run.error = f"{type(exc).__name__}: {exc}"[:2000]
                run.finished_at = datetime.now(UTC)
                db.commit()
        return "failed"
