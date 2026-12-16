"""趋势接口（DEVELOPMENT_PLAN §7.4）：概览、信号与主题/实体每日指标。"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Entity, EntityMetricDaily, Topic, TopicMetricDaily, TrendSignal
from app.db.session import get_db

router = APIRouter(prefix="/trends", tags=["trends"])


def _signal_to_dict(signal: TrendSignal, topic_name: str | None = None, entity_name: str | None = None) -> dict[str, Any]:
    return {
        "id": signal.id,
        "trend_type": signal.trend_type,
        "topic_id": signal.topic_id,
        "topic_name": topic_name,
        "entity_id": signal.entity_id,
        "entity_name": entity_name,
        "period_start": signal.period_start.isoformat(),
        "period_end": signal.period_end.isoformat(),
        "strength": float(signal.strength) if signal.strength is not None else None,
        "explanation": signal.explanation,
        "evidence": signal.evidence or [],
        "detector_version": signal.detector_version,
        "created_at": signal.created_at.isoformat() if signal.created_at else None,
    }


def _topic_metric_to_dict(row: TopicMetricDaily) -> dict[str, Any]:
    return {
        "topic_id": int(row.topic_id),
        "metric_date": row.metric_date.isoformat(),
        "event_count": row.event_count,
        "article_count": row.article_count,
        "weighted_score": float(row.weighted_score or 0),
        "source_count": row.source_count,
        "github_stars_delta": row.github_stars_delta,
        "discussion_count": row.discussion_count,
        "heat_score": float(row.heat_score or 0),
        "growth_rate_7d": float(row.growth_rate_7d) if row.growth_rate_7d is not None else None,
        "heat_formula_version": row.heat_formula_version,
    }


def _entity_metric_to_dict(row: EntityMetricDaily) -> dict[str, Any]:
    return {
        "entity_id": int(row.entity_id),
        "metric_date": row.metric_date.isoformat(),
        "event_count": row.event_count,
        "article_count": row.article_count,
        "weighted_score": float(row.weighted_score or 0),
        "source_count": row.source_count,
        "github_stars_delta": row.github_stars_delta,
        "discussion_count": row.discussion_count,
        "heat_score": float(row.heat_score or 0),
        "growth_rate_7d": float(row.growth_rate_7d) if row.growth_rate_7d is not None else None,
        "heat_formula_version": row.heat_formula_version,
    }


@router.get("/overview")
def overview(days: int = 7, db: Session = Depends(get_db)) -> dict[str, Any]:
    days = max(1, min(days, 90))
    latest_date = db.scalar(select(func.max(TopicMetricDaily.metric_date)))
    payload: dict[str, Any] = {
        "latest_metric_date": latest_date.isoformat() if latest_date else None,
        "top_topics": [],
        "top_entities": [],
        "latest_signals": [],
        "counts": {},
    }
    if latest_date is None:
        return payload
    since = latest_date - timedelta(days=days - 1)
    topic_rows = db.execute(
        select(TopicMetricDaily, Topic)
        .join(Topic, Topic.id == TopicMetricDaily.topic_id)
        .where(TopicMetricDaily.metric_date == latest_date)
        .order_by(TopicMetricDaily.heat_score.desc())
        .limit(5)
    ).all()
    payload["top_topics"] = [
        {**_topic_metric_to_dict(row), "topic_name": topic.name, "slug": topic.slug} for row, topic in topic_rows
    ]
    entity_rows = db.execute(
        select(EntityMetricDaily, Entity)
        .join(Entity, Entity.id == EntityMetricDaily.entity_id)
        .where(EntityMetricDaily.metric_date == latest_date)
        .order_by(EntityMetricDaily.heat_score.desc())
        .limit(5)
    ).all()
    payload["top_entities"] = [
        {**_entity_metric_to_dict(row), "entity_name": entity.canonical_name} for row, entity in entity_rows
    ]
    signals = db.scalars(select(TrendSignal).order_by(TrendSignal.created_at.desc(), TrendSignal.id.desc()).limit(10)).all()
    payload["latest_signals"] = [_signal_to_dict(s) for s in signals]
    payload["counts"] = {
        "topics": int(
            db.scalar(
                select(func.count(func.distinct(TopicMetricDaily.topic_id))).where(TopicMetricDaily.metric_date >= since)
            )
            or 0
        ),
        "entities": int(
            db.scalar(
                select(func.count(func.distinct(EntityMetricDaily.entity_id))).where(
                    EntityMetricDaily.metric_date >= since
                )
            )
            or 0
        ),
        "signals": int(db.scalar(select(func.count()).select_from(TrendSignal)) or 0),
    }
    return payload


@router.get("/signals")
def list_signals(
    trend_type: str | None = None,
    topic_id: int | None = None,
    entity_id: int | None = None,
    period_start: date | None = None,
    period_end: date | None = None,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    limit = max(1, min(limit, 100))
    stmt = select(TrendSignal).order_by(
        TrendSignal.period_end.desc(), TrendSignal.strength.desc().nullslast(), TrendSignal.id.desc()
    )
    if trend_type:
        stmt = stmt.where(TrendSignal.trend_type == trend_type)
    if topic_id:
        stmt = stmt.where(TrendSignal.topic_id == topic_id)
    if entity_id:
        stmt = stmt.where(TrendSignal.entity_id == entity_id)
    if period_start:
        stmt = stmt.where(TrendSignal.period_end >= period_start)
    if period_end:
        stmt = stmt.where(TrendSignal.period_start <= period_end)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    signals = db.scalars(stmt.offset(offset).limit(limit)).all()
    topic_ids = [int(s.topic_id) for s in signals if s.topic_id]
    entity_ids = [int(s.entity_id) for s in signals if s.entity_id]
    topics = (
        {
            int(row[0]): str(row[1])
            for row in db.execute(select(Topic.id, Topic.name).where(Topic.id.in_(topic_ids))).all()
        }
        if topic_ids
        else {}
    )
    entities = (
        {int(r[0]): str(r[1]) for r in db.execute(select(Entity.id, Entity.canonical_name).where(Entity.id.in_(entity_ids))).all()}
        if entity_ids
        else {}
    )
    return {
        "total": int(total),
        "items": [
            _signal_to_dict(
                signal,
                topic_name=topics.get(int(signal.topic_id)) if signal.topic_id else None,
                entity_name=entities.get(int(signal.entity_id)) if signal.entity_id else None,
            )
            for signal in signals
        ],
    }


@router.get("/metrics/topics")
def topic_metrics(
    topic_id: int | None = None,
    slug: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 60,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if topic_id is None and slug:
        topic_id = db.scalar(select(Topic.id).where(Topic.slug == slug))
    if topic_id is None:
        raise HTTPException(status_code=400, detail="需要提供 topic_id 或 slug")
    topic = db.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status_code=404, detail="主题不存在")
    stmt = select(TopicMetricDaily).where(TopicMetricDaily.topic_id == topic_id).order_by(TopicMetricDaily.metric_date)
    if date_from:
        stmt = stmt.where(TopicMetricDaily.metric_date >= date_from)
    if date_to:
        stmt = stmt.where(TopicMetricDaily.metric_date <= date_to)
    rows = db.scalars(stmt.limit(max(1, min(limit, 365)))).all()
    return {"topic_id": int(topic.id), "topic_name": topic.name, "items": [_topic_metric_to_dict(row) for row in rows]}


@router.get("/metrics/entities")
def entity_metrics(
    entity_id: int,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 60,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    entity = db.get(Entity, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail="实体不存在")
    stmt = (
        select(EntityMetricDaily)
        .where(EntityMetricDaily.entity_id == entity_id)
        .order_by(EntityMetricDaily.metric_date)
    )
    if date_from:
        stmt = stmt.where(EntityMetricDaily.metric_date >= date_from)
    if date_to:
        stmt = stmt.where(EntityMetricDaily.metric_date <= date_to)
    rows = db.scalars(stmt.limit(max(1, min(limit, 365)))).all()
    return {
        "entity_id": int(entity.id),
        "entity_name": entity.canonical_name,
        "items": [_entity_metric_to_dict(row) for row in rows],
    }
