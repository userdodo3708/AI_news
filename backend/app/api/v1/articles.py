"""资讯与文章接口（DEVELOPMENT_PLAN §7.2）。"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db.models import (
    Article,
    ArticleChunk,
    ArticleEntity,
    ArticleTopic,
    Entity,
    Event,
    Report,
    ReportCitation,
    Source,
)
from app.db.session import get_db

router = APIRouter(prefix="/articles", tags=["articles"])


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def article_to_dict(article: Article, source: Source | None = None) -> dict[str, Any]:
    return {
        "id": article.id,
        "title": article.title,
        "url": article.url,
        "source": {"id": source.id, "name": source.name, "credibility_tier": source.credibility_tier}
        if source
        else {"id": article.source_id},
        "author": article.author,
        "language": article.language,
        "published_at": _iso(article.published_at),
        "summary": article.summary,
        "summary_zh": article.summary_zh,
        "key_points": article.key_points or [],
        "category": article.category,
        "tags": article.tags or [],
        "importance_score": float(article.importance_score) if article.importance_score is not None else None,
        "novelty_score": float(article.novelty_score) if article.novelty_score is not None else None,
        "credibility_score": float(article.credibility_score) if article.credibility_score is not None else None,
        "final_score": float(article.final_score) if article.final_score is not None else None,
        "status": article.status,
        "duplicate_of": article.duplicate_of,
        "event_id": article.event_id,
        "model_version": article.model_version,
        "prompt_version": article.prompt_version,
        "analyzed_at": _iso(article.analyzed_at),
        "created_at": _iso(article.created_at),
    }


@router.get("")
def list_articles(
    category: str | None = None,
    source_id: int | None = None,
    topic_id: int | None = None,
    entity_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_score: float | None = Query(default=None, ge=0, le=100),
    q: str | None = None,
    status: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conditions = [Article.duplicate_of.is_(None)]
    if category:
        conditions.append(Article.category == category)
    if source_id:
        conditions.append(Article.source_id == source_id)
    if status:
        conditions.append(Article.status == status)
    else:
        conditions.append(Article.status.in_(("analyzed", "reviewed")))
    if min_score is not None:
        conditions.append(Article.final_score >= min_score)
    if date_from:
        conditions.append(func.date(Article.published_at) >= date_from)
    if date_to:
        conditions.append(func.date(Article.published_at) <= date_to)
    if q:
        like = f"%{q}%"
        conditions.append(or_(Article.title.ilike(like), Article.summary.ilike(like)))
    if topic_id:
        conditions.append(
            Article.id.in_(select(ArticleTopic.article_id).where(ArticleTopic.topic_id == topic_id))
        )
    if entity_id:
        conditions.append(
            Article.id.in_(select(ArticleEntity.article_id).where(ArticleEntity.entity_id == entity_id))
        )

    total = db.scalar(select(func.count()).select_from(Article).where(*conditions)) or 0
    stmt = (
        select(Article, Source)
        .join(Source, Source.id == Article.source_id)
        .where(*conditions)
        .order_by(Article.final_score.desc().nullslast(), Article.published_at.desc().nullslast(), Article.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = db.execute(stmt).all()
    return {
        "items": [article_to_dict(article, source) for article, source in rows],
        "total": int(total),
        "page": page,
        "page_size": page_size,
    }


@router.get("/{article_id}")
def get_article(article_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    row = db.execute(
        select(Article, Source).join(Source, Source.id == Article.source_id).where(Article.id == article_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="article not found")
    article, source = row
    data = article_to_dict(article, source)

    entities = [
        {
            "id": entity.id,
            "name": entity.name,
            "canonical_name": entity.canonical_name,
            "entity_type": entity.entity_type,
            "role": link.role,
            "mention_count": link.mention_count,
            "confidence": float(link.confidence) if link.confidence is not None else None,
        }
        for entity, link in db.execute(
            select(Entity, ArticleEntity)
            .join(ArticleEntity, ArticleEntity.entity_id == Entity.id)
            .where(ArticleEntity.article_id == article.id)
            .order_by(Entity.canonical_name)
        ).all()
    ]
    event = db.get(Event, article.event_id) if article.event_id else None
    citations = [
        {"report_id": report.id, "title": report.title, "status": report.status, "ref_no": citation.ref_no}
        for report, citation in db.execute(
            select(Report, ReportCitation)
            .join(ReportCitation, ReportCitation.report_id == Report.id)
            .where(ReportCitation.article_id == article.id)
            .order_by(Report.id.desc())
        ).all()
    ]
    chunk_count = db.scalar(select(func.count()).select_from(ArticleChunk).where(ArticleChunk.article_id == article.id))
    data.update(
        {
            "entities": entities,
            "event": {"id": event.id, "title": event.title, "verification_status": event.verification_status} if event else None,
            "reports": citations,
            "chunk_count": int(chunk_count or 0),
            "original_url": article.url,
        }
    )
    return data
