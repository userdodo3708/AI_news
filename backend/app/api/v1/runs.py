"""任务与 Agent 运行追踪接口（DEVELOPMENT_PLAN §7.1）。"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import require_editor
from app.db.models import AgentRun, AgentStep, User
from app.db.session import get_db
from app.services.runs import (
    cancel_run,
    create_run,
    run_to_dict,
    step_to_dict,
    submit_resume,
    submit_run,
)

router = APIRouter(prefix="/runs", tags=["runs"])


class RunCreate(BaseModel):
    goal: str = Field(min_length=1, max_length=2000)
    trigger_type: Literal["user", "schedule", "subscription"] = "user"
    token_budget: int | None = Field(default=None, ge=1000, le=2_000_000)
    max_steps: int | None = Field(default=None, ge=1, le=1000)


class RunResume(BaseModel):
    decision: Literal["approve", "reject"] = "approve"


@router.post("", status_code=201)
def create_run_endpoint(
    body: RunCreate,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> dict:
    run = create_run(
        db,
        goal=body.goal,
        trigger_type=body.trigger_type,
        user_id=int(user.id),
        token_budget=body.token_budget,
        max_steps=body.max_steps,
    )
    queued = submit_run(run.id)
    data = run_to_dict(run)
    data["enqueued"] = queued
    return data


@router.get("")
def list_runs(limit: int = 20, offset: int = 0, status: str | None = None, db: Session = Depends(get_db)) -> dict:
    limit = max(1, min(limit, 100))
    stmt = select(AgentRun).order_by(AgentRun.id.desc()).offset(offset).limit(limit)
    if status:
        stmt = stmt.where(AgentRun.status == status)
    items = db.scalars(stmt).all()
    return {"items": [run_to_dict(r) for r in items], "limit": limit, "offset": offset}


@router.get("/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db)) -> dict:
    run = db.get(AgentRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    return run_to_dict(run)


@router.get("/{run_id}/steps")
def get_run_steps(run_id: int, db: Session = Depends(get_db)) -> dict:
    run = db.get(AgentRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    steps = db.scalars(select(AgentStep).where(AgentStep.run_id == run_id).order_by(AgentStep.step_no)).all()
    return {"run_id": run_id, "status": run.status, "items": [step_to_dict(s) for s in steps]}


@router.post("/{run_id}/cancel")
def cancel_run_endpoint(
    run_id: int, user: User = Depends(require_editor), db: Session = Depends(get_db)
) -> dict:
    run = db.get(AgentRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    if run.status not in ("queued", "running", "waiting_review"):
        raise HTTPException(status_code=409, detail=f"当前状态不可取消: {run.status}")
    return run_to_dict(cancel_run(db, run))


@router.post("/{run_id}/resume", status_code=202)
def resume_run_endpoint(
    run_id: int, body: RunResume, user: User = Depends(require_editor), db: Session = Depends(get_db)
) -> dict:
    run = db.get(AgentRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    if run.status not in ("waiting_review", "failed"):
        raise HTTPException(status_code=409, detail=f"当前状态不可恢复: {run.status}")
    queued = submit_resume(run_id, body.decision)
    return {"run_id": run_id, "status": run.status, "decision": body.decision, "enqueued": queued}


@router.get("/{run_id}/stream")
async def stream_run(run_id: int, db: Session = Depends(get_db)) -> StreamingResponse:
    run = db.get(AgentRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")

    async def event_gen() -> AsyncIterator[str]:
        last_step = 0
        terminal = {"succeeded", "failed", "cancelled", "waiting_review"}
        for _ in range(120):  # 最多约 60 秒，之后客户端可重新连接
            db.expire_all()
            current = db.get(AgentRun, run_id)
            if current is None:
                yield "event: error\ndata: {\"detail\": \"run not found\"}\n\n"
                return
            steps = db.scalars(
                select(AgentStep)
                .where(AgentStep.run_id == run_id, AgentStep.step_no > last_step)
                .order_by(AgentStep.step_no)
            ).all()
            for s in steps:
                last_step = s.step_no
                yield "event: step\ndata: " + json.dumps(step_to_dict(s), ensure_ascii=False) + "\n\n"
            status_payload = {
                "run_id": run_id,
                "status": current.status,
                "tokens_used": current.tokens_used,
                "error": current.error,
            }
            yield "event: status\ndata: " + json.dumps(status_payload, ensure_ascii=False) + "\n\n"
            if current.status in terminal:
                return
            await asyncio.sleep(1.0)

    return StreamingResponse(event_gen(), media_type="text/event-stream")
