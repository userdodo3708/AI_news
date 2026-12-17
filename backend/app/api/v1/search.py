"""检索与问答接口（DEVELOPMENT_PLAN §7.2 / §6.5）。"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.report import ReportAgent
from app.core.config import get_settings
from app.core.llm import LLMClient
from app.core.observability import get_tracer, trace_id_for_run, trace_scope
from app.core.security import require_viewer
from app.db.models import User
from app.db.session import get_db
from app.runtime.context import AgentContext
from app.runtime.errors import AgentError
from app.services.runs import create_run
from app.services.search import SearchError, SearchFilters, hybrid_search

router = APIRouter(tags=["search"])


class FilterBody(BaseModel):
    category: str | None = None
    source_id: int | None = None
    topic_id: int | None = None
    entity_id: int | None = None
    date_from: date | None = None
    date_to: date | None = None
    min_score: float | None = Field(default=None, ge=0, le=100)


class SearchBody(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    filters: FilterBody = Field(default_factory=FilterBody)
    top_k: int = Field(default=8, ge=1, le=50)


class QaBody(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    filters: FilterBody = Field(default_factory=FilterBody)
    top_k: int = Field(default=8, ge=1, le=20)
    stream: bool = False


def _filters(body: FilterBody) -> SearchFilters:
    return SearchFilters(
        category=body.category,
        source_id=body.source_id,
        topic_id=body.topic_id,
        entity_id=body.entity_id,
        date_from=body.date_from,
        date_to=body.date_to,
        min_score=body.min_score,
    )


@router.post("/search")
def search(body: SearchBody, db: Session = Depends(get_db)) -> dict[str, Any]:
    settings = get_settings()
    try:
        return hybrid_search(
            db,
            settings,
            body.query,
            filters=_filters(body.filters),
            top_k=body.top_k,
        )
    except SearchError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _run_qa(db: Session, body: QaBody, *, user_id: int | None = None) -> dict[str, Any]:
    settings = get_settings()
    run = create_run(db, goal=body.question, trigger_type="user", user_id=user_id, settings=settings)
    run.status = "running"
    run.started_at = datetime.now(UTC)
    # T-01 问答任务根 trace（/qa 不经 LangGraph，直接在此建立 trace 与作用域）
    tracer = get_tracer(settings)
    trace_id = trace_id_for_run(run.id, settings)
    run.langfuse_trace_id = trace_id
    db.commit()
    root_meta = {
        "run_id": run.id,
        "trigger_type": "user",
        "intent": "qa",
        "goal": body.question[:300],
        "token_budget": run.token_budget,
        "max_steps": 10,
        "top_k": body.top_k,
    }
    root = tracer.span(trace_id, f"run:{run.id}:qa", input={"goal": body.question[:300]}, metadata=root_meta)
    ctx = AgentContext(
        agent_name="report",
        goal=body.question,
        run_id=run.id,
        token_budget=int(run.token_budget or settings.default_token_budget),
        max_steps=10,
        params={
            "question": body.question,
            "top_k": body.top_k,
            **body.filters.model_dump(exclude_none=True),
        },
        db=db,
    )
    agent = ReportAgent(settings=settings, llm=LLMClient(settings))
    result: dict[str, Any] | None = None
    try:
        with trace_scope(trace_id, run_id=run.id, agent="report", stage="qa"):
            result = agent.run(ctx, action="qa")
        run.status, run.error = "succeeded", None
    except (AgentError, SearchError) as exc:
        run.status, run.error = "failed", str(exc)[:2000]
        db.commit()
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        run.finished_at = datetime.now(UTC)
        db.commit()
        failed = run.status != "succeeded"
        root.update(
            output={
                "status": run.status,
                "retrieved": (result or {}).get("retrieved"),
                "citations": len((result or {}).get("citations") or []),
                "refusal": (result or {}).get("answer") == "知识库中没有足够信息。",
            },
            metadata={
                **root_meta, "status": run.status, "tokens_used": int(run.tokens_used or 0),
                "error": (run.error or "")[:300] or None,
            },
            level="ERROR" if failed else "DEFAULT",
            status_message=(run.error or None) if failed else None,
        ).end()
        tracer.flush()
    result["run_id"] = run.id
    return result


@router.post("/qa")
def qa(
    body: QaBody,
    user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> Any:
    result = _run_qa(db, body, user_id=int(user.id))
    if not body.stream:
        return result

    def event_gen():
        yield "event: meta\ndata: " + json.dumps(
            {"run_id": result["run_id"], "retrieved": result["retrieved"], "citations": result["citations"]},
            ensure_ascii=False,
        ) + "\n\n"
        yield "event: delta\ndata: " + json.dumps({"text": result["answer"]}, ensure_ascii=False) + "\n\n"
        yield "event: done\ndata: " + json.dumps({"run_id": result["run_id"]}, ensure_ascii=False) + "\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")
