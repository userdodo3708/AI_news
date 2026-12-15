"""agent_steps / agent_runs 审计落库。"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AgentRun, AgentStep

MAX_JSON_CHARS = 8000


def safe_json(value: Any, *, max_chars: int = MAX_JSON_CHARS) -> Any:
    """把任意值转为可写入 JSONB 的结构，并对超长内容截断。"""
    if value is None:
        return None
    try:
        text = json.dumps(value, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return {"_repr": str(value)[:max_chars]}
    if len(text) <= max_chars:
        return json.loads(text)
    return {"_truncated": True, "_preview": text[:max_chars]}


def next_step_no(db: Session, run_id: int) -> int:
    current = db.scalar(select(func.coalesce(func.max(AgentStep.step_no), 0)).where(AgentStep.run_id == run_id))
    return int(current or 0) + 1


def record_step(
    db: Session | None,
    run_id: int | None,
    *,
    agent_name: str,
    tool_name: str | None = None,
    input: Any = None,
    output: Any = None,
    tokens_in: int = 0,
    tokens_out: int = 0,
    latency_ms: int = 0,
    status: str = "ok",
    error: str | None = None,
    cost_usd: float = 0.0,
) -> int | None:
    """写入一条 agent_steps 记录并累加 agent_runs 的 token / 成本；无 db 或 run_id 时为空操作。"""
    if db is None or run_id is None:
        return None
    step_no = next_step_no(db, run_id)
    db.add(
        AgentStep(
            run_id=run_id,
            step_no=step_no,
            agent_name=agent_name,
            tool_name=tool_name,
            input=safe_json(input),
            output=safe_json(output),
            tokens_in=int(tokens_in or 0),
            tokens_out=int(tokens_out or 0),
            latency_ms=int(latency_ms or 0),
            status=status,
            error=(error or None) and str(error)[:2000],
        )
    )
    run = db.get(AgentRun, run_id)
    if run is not None:
        run.tokens_used = int(run.tokens_used or 0) + int(tokens_in or 0) + int(tokens_out or 0)
        run.cost_usd = float(run.cost_usd or 0) + float(cost_usd or 0)
    db.commit()
    return step_no
