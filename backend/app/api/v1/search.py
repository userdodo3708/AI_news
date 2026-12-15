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


def _run_qa(db: Session, body: QaBody) -> dict[str, Any]:
    settings = get_settings()
    run = create_run(db, goal=body.question, trigger_type="user", settings=settings)
    run.status = "running"
    run.started_at = datetime.now(UTC)
    db.commit()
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
    try:
        result = agent.run(ctx, action="qa")
        run.status, run.error = "succeeded", None
    except (AgentError, SearchError) as exc:
        run.status, run.error = "failed", str(exc)[:2000]
        db.commit()
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        run.finished_at = datetime.now(UTC)
        db.commit()
    result["run_id"] = run.id
    return result


@router.post("/qa")
def qa(body: QaBody, db: Session = Depends(get_db)) -> Any:
    result = _run_qa(db, body)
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
