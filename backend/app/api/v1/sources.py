"""信源与采集管理接口（DEVELOPMENT_PLAN §7.6）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import require_admin, require_editor
from app.db.models import CrawlRun, Source, User
from app.db.session import get_db

router = APIRouter(prefix="/sources", tags=["sources"])


class SourceUpdate(BaseModel):
    enabled: bool | None = None
    fetch_interval_minutes: int | None = Field(default=None, ge=5, le=1440)


def source_to_dict(source: Source) -> dict[str, Any]:
    return {
        "id": source.id,
        "name": source.name,
        "source_type": source.source_type,
        "homepage_url": source.homepage_url,
        "feed_url": source.feed_url,
        "fetch_method": source.fetch_method,
        "language": source.language,
        "credibility_tier": source.credibility_tier,
        "source_weight": float(source.source_weight or 0),
        "fetch_interval_minutes": source.fetch_interval_minutes,
        "store_full_text": source.store_full_text,
        "enabled": source.enabled,
        "robots_allowed": source.robots_allowed,
        "last_status": source.last_status,
        "last_fetched_at": source.last_fetched_at.isoformat() if source.last_fetched_at else None,
        "consecutive_failures": source.consecutive_failures,
    }


@router.get("")
def list_sources(enabled: bool | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    stmt = select(Source).order_by(Source.id)
    if enabled is not None:
        stmt = stmt.where(Source.enabled.is_(enabled))
    items = db.scalars(stmt).all()
    return {"items": [source_to_dict(s) for s in items], "total": len(items)}


@router.patch("/{source_id}")
def update_source(
    source_id: int,
    body: SourceUpdate,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    source = db.get(Source, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="source not found")
    if body.enabled is not None:
        source.enabled = body.enabled
    if body.fetch_interval_minutes is not None:
        source.fetch_interval_minutes = body.fetch_interval_minutes
    db.commit()
    db.refresh(source)
    return source_to_dict(source)


@router.get("/{source_id}/crawl-runs")
def list_crawl_runs(source_id: int, limit: int = 20, db: Session = Depends(get_db)) -> dict[str, Any]:
    source = db.get(Source, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="source not found")
    rows = db.scalars(
        select(CrawlRun).where(CrawlRun.source_id == source_id).order_by(CrawlRun.id.desc()).limit(max(1, min(limit, 100)))
    ).all()
    return {
        "items": [
            {
                "id": run.id,
                "status": run.status,
                "items_found": run.items_found,
                "items_new": run.items_new,
                "error": run.error,
                "started_at": run.started_at.isoformat() if isinstance(run.started_at, datetime) else None,
                "finished_at": run.finished_at.isoformat() if isinstance(run.finished_at, datetime) else None,
            }
            for run in rows
        ]
    }


@router.post("/{source_id}/crawl", status_code=202)
def trigger_crawl(
    source_id: int,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    source = db.get(Source, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="source not found")
    from app.workers.tasks.collect import collect_source_task

    collect_source_task.delay(source_id)
    return {"source_id": source_id, "enqueued": True}
