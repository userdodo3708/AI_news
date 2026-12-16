"""Celery 任务公共执行封装：统一创建 AgentRun、执行 LangGraph 与失败落库。"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from app.core.config import Settings, get_settings
from app.db.models import AgentRun
from app.db.session import SessionLocal
from app.services.runs import create_run, execute_run

logger = logging.getLogger(__name__)


def execute_goal(
    goal: str,
    *,
    trigger_type: str = "schedule",
    settings: Settings | None = None,
    max_steps: int | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    with SessionLocal() as db:
        run = create_run(db, goal=goal, trigger_type=trigger_type, settings=settings, max_steps=max_steps)
        run_id = int(run.id)
    try:
        status = execute_run(run_id)
    except Exception as exc:  # noqa: BLE001
        logger.exception("定时任务 %s（%s）失败", run_id, goal)
        with SessionLocal() as db:
            record = db.get(AgentRun, run_id)
            if record is not None and record.status not in ("cancelled", "succeeded"):
                record.status = "failed"
                record.error = f"{type(exc).__name__}: {exc}"[:2000]
                record.finished_at = datetime.now(UTC)
                db.commit()
        return {"run_id": run_id, "status": "failed", "error": str(exc)[:300]}
    return {"run_id": run_id, "status": status}
