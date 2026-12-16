"""实体、主题与图谱接口（DEVELOPMENT_PLAN §7.3）。"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from app.db.models import Article, ArticleEntity, ArticleTopic, Entity, EntityRelation, KnowledgeItem, Topic
from app.db.session import get_db

router = APIRouter(tags=["knowledge-graph"])


def _entity_to_dict(entity: Entity) -> dict[str, Any]:
    return {
        "id": entity.id,
        "name": entity.name,
        "canonical_name": entity.canonical_name,
        "entity_type": entity.entity_type,
        "aliases": entity.aliases or [],
        "description": entity.description,
        "mention_count": entity.mention_count,
        "merged_into": entity.merged_into,
        "first_seen_at": entity.first_seen_at.isoformat() if entity.first_seen_at else None,
        "last_seen_at": entity.last_seen_at.isoformat() if entity.last_seen_at else None,
    }


def _relation_rows(db: Session, entity_id: int, predicate: str | None, direction: str, limit: int) -> list[dict[str, Any]]:
    subject = aliased(Entity)
    obj = aliased(Entity)
    stmt = (
        select(EntityRelation, subject.canonical_name, obj.canonical_name)
        .join(subject, EntityRelation.subject_id == subject.id)
        .join(obj, EntityRelation.object_id == obj.id)
        .order_by(EntityRelation.id.desc())
        .limit(max(1, min(limit, 200)))
    )
    if direction == "out":
        stmt = stmt.where(EntityRelation.subject_id == entity_id)
    elif direction == "in":
        stmt = stmt.where(EntityRelation.object_id == entity_id)
    else:
        stmt = stmt.where(or_(EntityRelation.subject_id == entity_id, EntityRelation.object_id == entity_id))
    if predicate:
        stmt = stmt.where(EntityRelation.predicate == predicate)
    return [
        {
            "id": int(relation.id),
            "subject_id": int(relation.subject_id),
            "subject": subject_name,
            "predicate": relation.predicate,
            "object_id": int(relation.object_id),
            "object": object_name,
            "article_id": int(relation.article_id),
            "confidence": float(relation.confidence) if relation.confidence is not None else None,
        }
        for relation, subject_name, object_name in db.execute(stmt).all()
    ]


# ------------------------------------------------------------------- entities
@router.get("/entities")
def list_entities(
    q: str | None = Query(default=None, max_length=100),
    entity_type: str | None = None,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    limit = max(1, min(limit, 100))
    stmt = select(Entity).where(Entity.merged_into.is_(None)).order_by(Entity.mention_count.desc(), Entity.id)
    if q:
        stmt = stmt.where(or_(Entity.canonical_name.ilike(f"%{q}%"), Entity.name.ilike(f"%{q}%")))
    if entity_type:
        stmt = stmt.where(Entity.entity_type == entity_type)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    return {"total": int(total), "items": [_entity_to_dict(e) for e in db.scalars(stmt.offset(offset).limit(limit)).all()]}


@router.get("/entities/{entity_id}")
def get_entity(entity_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    entity = db.get(Entity, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail="实体不存在")
    articles = db.execute(
        select(Article, ArticleEntity.role, ArticleEntity.mention_count)
        .join(ArticleEntity, ArticleEntity.article_id == Article.id)
        .where(ArticleEntity.entity_id == entity_id)
        .order_by(Article.final_score.desc().nullslast(), Article.id.desc())
        .limit(10)
    ).all()
    knowledge_count = db.scalar(
        select(func.count()).select_from(KnowledgeItem).where(KnowledgeItem.entity_id == entity_id)
    ) or 0
    data = _entity_to_dict(entity)
    data["articles"] = [
        {
            "article_id": int(article.id),
            "title": article.title,
            "url": article.url,
            "final_score": float(article.final_score) if article.final_score is not None else None,
            "role": role,
            "mention_count": int(mention or 0),
        }
        for article, role, mention in articles
    ]
    data["knowledge_count"] = int(knowledge_count)
    data["relations"] = _relation_rows(db, entity_id, None, "both", 30)
    return data


@router.get("/entities/{entity_id}/relations")
def list_entity_relations(
    entity_id: int,
    predicate: str | None = None,
    direction: Literal["in", "out", "both"] = "both",
    limit: int = 50,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if db.get(Entity, entity_id) is None:
        raise HTTPException(status_code=404, detail="实体不存在")
    rows = _relation_rows(db, entity_id, predicate, direction, limit)
    return {"total": len(rows), "items": rows}


# --------------------------------------------------------------------- topics
@router.get("/topics")
def list_topics(
    q: str | None = Query(default=None, max_length=100),
    status: str | None = None,
    origin: str | None = None,
    limit: int = 30,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    limit = max(1, min(limit, 100))
    stmt = select(Topic).order_by(Topic.id)
    if q:
        stmt = stmt.where(or_(Topic.name.ilike(f"%{q}%"), Topic.slug.ilike(f"%{q}%")))
    if status:
        stmt = stmt.where(Topic.status == status)
    if origin:
        stmt = stmt.where(Topic.origin == origin)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    topics = db.scalars(stmt.offset(offset).limit(limit)).all()
    counts = (
        dict(
            db.execute(
                select(ArticleTopic.topic_id, func.count())
                .where(ArticleTopic.topic_id.in_([t.id for t in topics]))
                .group_by(ArticleTopic.topic_id)
            ).all()
        )
        if topics
        else {}
    )
    return {
        "total": int(total),
        "items": [
            {
                "id": topic.id,
                "name": topic.name,
                "slug": topic.slug,
                "status": topic.status,
                "origin": topic.origin,
                "is_emerging": bool(topic.is_emerging),
                "keywords": topic.keywords or [],
                "article_count": int(counts.get(topic.id, 0)),
            }
            for topic in topics
        ],
    }


@router.get("/topics/{topic_id}")
def get_topic(topic_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    topic = db.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status_code=404, detail="主题不存在")
    articles = db.execute(
        select(Article)
        .join(ArticleTopic, ArticleTopic.article_id == Article.id)
        .where(ArticleTopic.topic_id == topic_id)
        .order_by(Article.final_score.desc().nullslast(), Article.id.desc())
        .limit(10)
    ).scalars().all()
    knowledge_count = db.scalar(
        select(func.count()).select_from(KnowledgeItem).where(KnowledgeItem.topic_id == topic_id)
    ) or 0
    return {
        "id": topic.id,
        "name": topic.name,
        "slug": topic.slug,
        "description": topic.description,
        "status": topic.status,
        "origin": topic.origin,
        "is_emerging": bool(topic.is_emerging),
        "keywords": topic.keywords or [],
        "knowledge_count": int(knowledge_count),
        "articles": [
            {
                "article_id": int(article.id),
                "title": article.title,
                "url": article.url,
                "category": article.category,
                "final_score": float(article.final_score) if article.final_score is not None else None,
            }
            for article in articles
        ],
    }


# ---------------------------------------------------------------------- graph
@router.get("/graph")
def graph(
    entity_id: int | None = None,
    topic_id: int | None = None,
    depth: int = 1,
    limit: int = 50,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    limit = max(1, min(limit, 200))
    depth = max(1, min(depth, 2))
    seed_ids: set[int] = set()
    nodes: dict[int, dict[str, Any]] = {}
    topic_node: dict[str, Any] | None = None

    if entity_id:
        if db.get(Entity, entity_id) is None:
            raise HTTPException(status_code=404, detail="实体不存在")
        seed_ids = {entity_id}
    elif topic_id:
        topic = db.get(Topic, topic_id)
        if topic is None:
            raise HTTPException(status_code=404, detail="主题不存在")
        topic_node = {"id": f"topic-{topic.id}", "type": "topic", "label": topic.name}
        seed_ids = {
            int(row)
            for row in db.scalars(
                select(ArticleEntity.entity_id)
                .join(ArticleTopic, ArticleTopic.article_id == ArticleEntity.article_id)
                .where(ArticleTopic.topic_id == topic_id)
            ).all()
        }
    else:
        raise HTTPException(status_code=400, detail="需要提供 entity_id 或 topic_id")

    frontier = set(seed_ids)
    edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[int, str, int]] = set()
    for _ in range(depth):
        if not frontier or len(edges) >= limit:
            break
        rows = db.execute(
            select(EntityRelation)
            .where(or_(EntityRelation.subject_id.in_(frontier), EntityRelation.object_id.in_(frontier)))
            .limit(limit)
        ).scalars().all()
        next_frontier: set[int] = set()
        for relation in rows:
            key = (int(relation.subject_id), relation.predicate, int(relation.object_id))
            if key in seen_edges:
                continue
            seen_edges.add(key)
            edges.append(
                {
                    "source": int(relation.subject_id),
                    "target": int(relation.object_id),
                    "predicate": relation.predicate,
                    "article_id": int(relation.article_id),
                }
            )
            next_frontier.update({int(relation.subject_id), int(relation.object_id)})
        frontier = next_frontier - set(nodes)
    node_ids = set(seed_ids) | {edge["source"] for edge in edges} | {edge["target"] for edge in edges}
    if node_ids:
        for entity in db.scalars(select(Entity).where(Entity.id.in_(list(node_ids)[:limit]))).all():
            nodes[int(entity.id)] = {
                "id": int(entity.id),
                "type": "entity",
                "label": entity.canonical_name,
                "entity_type": entity.entity_type,
            }
    result_nodes = list(nodes.values())
    if topic_node is not None and depth >= 1:
        result_nodes.append(topic_node)
        for node in list(result_nodes):
            if node.get("type") == "entity" and int(node["id"]) in seed_ids:
                edges.append({"source": topic_node["id"], "target": node["id"], "predicate": "topic_contains", "article_id": None})
    return {"nodes": result_nodes, "edges": edges[: limit * 4]}
