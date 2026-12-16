"""知识库接口（DEVELOPMENT_PLAN §7.3）：知识条目列表/详情与引用。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Article, Entity, KnowledgeCitation, KnowledgeItem, Topic
from app.db.session import get_db

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


def _item_to_dict(item: KnowledgeItem, *, entity_name: str | None = None, topic_name: str | None = None) -> dict[str, Any]:
    return {
        "id": item.id,
        "kind": item.kind,
        "title": item.title,
        "content": item.content,
        "status": item.status,
        "entity_id": item.entity_id,
        "entity_name": entity_name,
        "topic_id": item.topic_id,
        "topic_name": topic_name,
        "confidence": float(item.confidence) if item.confidence is not None else None,
        "supersedes_id": item.supersedes_id,
        "valid_from": item.valid_from.isoformat() if item.valid_from else None,
        "valid_to": item.valid_to.isoformat() if item.valid_to else None,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
    }


@router.get("")
def list_knowledge(
    kind: str | None = None,
    status: str | None = None,
    entity_id: int | None = None,
    topic_id: int | None = None,
    q: str | None = Query(default=None, max_length=200),
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    limit = max(1, min(limit, 100))
    stmt = select(KnowledgeItem).order_by(KnowledgeItem.updated_at.desc(), KnowledgeItem.id.desc())
    if kind:
        stmt = stmt.where(KnowledgeItem.kind == kind)
    if status:
        stmt = stmt.where(KnowledgeItem.status == status)
    if entity_id:
        stmt = stmt.where(KnowledgeItem.entity_id == entity_id)
    if topic_id:
        stmt = stmt.where(KnowledgeItem.topic_id == topic_id)
    if q:
        stmt = stmt.where(KnowledgeItem.title.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(stmt.offset(offset).limit(limit)).all()
    ids = [int(item.id) for item in items]
    citation_counts = (
        dict(
            db.execute(
                select(KnowledgeCitation.knowledge_item_id, func.count())
                .where(KnowledgeCitation.knowledge_item_id.in_(ids))
                .group_by(KnowledgeCitation.knowledge_item_id)
            ).all()
        )
        if ids
        else {}
    )
    entity_names = _name_map(db, Entity, [int(i.entity_id) for i in items if i.entity_id])
    topic_names = _name_map(db, Topic, [int(i.topic_id) for i in items if i.topic_id])
    return {
        "total": int(total),
        "items": [
            {
                **_item_to_dict(
                    item,
                    entity_name=entity_names.get(int(item.entity_id)) if item.entity_id else None,
                    topic_name=topic_names.get(int(item.topic_id)) if item.topic_id else None,
                ),
                "citation_count": int(citation_counts.get(item.id, 0)),
            }
            for item in items
        ],
    }


@router.get("/{item_id}")
def get_knowledge(item_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    item = db.get(KnowledgeItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="知识条目不存在")
    citations = db.execute(
        select(KnowledgeCitation, Article)
        .join(Article, Article.id == KnowledgeCitation.article_id)
        .where(KnowledgeCitation.knowledge_item_id == item_id)
        .order_by(KnowledgeCitation.article_id)
    ).all()
    entity = db.get(Entity, item.entity_id) if item.entity_id else None
    topic = db.get(Topic, item.topic_id) if item.topic_id else None
    data = _item_to_dict(item, entity_name=entity.canonical_name if entity else None, topic_name=topic.name if topic else None)
    data["citations"] = [
        {
            "article_id": int(row.article_id),
            "article_title": article.title,
            "article_url": article.url,
            "chunk_id": row.chunk_id,
            "quote": row.quote,
            "stance": row.stance,
        }
        for row, article in citations
    ]
    return data


def _name_map(db: Session, model: Any, ids: list[int]) -> dict[int, str]:
    if not ids:
        return {}
    attribute = model.canonical_name if model is Entity else model.name
    return {int(row[0]): str(row[1]) for row in db.execute(select(model.id, attribute).where(model.id.in_(ids))).all()}
