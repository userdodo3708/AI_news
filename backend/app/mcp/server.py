"""AI Radar MCP Server（DEVELOPMENT_PLAN §11，三期）：只读工具，供外部 Agent 调用。

工具：
- `search_articles`：混合检索（关键词 + 向量 RRF）文章片段
- `get_article`：文章详情（要点/实体/原文链接）
- `search_knowledge`：知识条目检索（带引用数）
- `get_trend_overview`：近期主题热度与趋势信号
- `list_sources`：已启用信源及采集间隔

约束：全部只读；不返回原文快照，仅摘要/元数据/链接；结果条数受限。
运行方式（stdio）：`python scripts/run_mcp_server.py`，由支持 MCP 的客户端拉起。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select

from app.core.config import Settings, get_settings
from app.db.models import (
    Article,
    ArticleEntity,
    Entity,
    KnowledgeCitation,
    KnowledgeItem,
    Source,
    Topic,
    TopicMetricDaily,
    TrendSignal,
)
from app.db.session import SessionLocal


def _settings() -> Settings:
    return get_settings()


def search_articles(query: str, top_k: int = 5, source_id: int | None = None) -> dict[str, Any]:
    """按关键词 + 向量混合检索文章；返回标题、摘要片段、评分与链接。"""
    from app.services.search import SearchFilters, hybrid_search

    top_k = max(1, min(int(top_k), 10))
    settings = _settings()
    with SessionLocal() as db:
        result = hybrid_search(db, settings, query, filters=SearchFilters(source_id=source_id), top_k=top_k)
        return {
            "query": query,
            "vector_ok": result.get("vector_ok"),
            "results": [
                {
                    "article_id": item["article_id"],
                    "title": item.get("title"),
                    "url": item.get("url"),
                    "snippet": item.get("snippet"),
                    "rrf_score": item.get("rrf_score"),
                    "vector_similarity": item.get("vector_similarity"),
                }
                for item in result.get("results", [])
            ],
        }


def get_article(article_id: int) -> dict[str, Any]:
    """获取单篇文章的摘要、要点（含证据）、实体与原文链接。"""
    with SessionLocal() as db:
        article = db.get(Article, int(article_id))
        if article is None:
            return {"error": "文章不存在", "article_id": int(article_id)}
        source = db.get(Source, article.source_id)
        entity_names = [
            str(row)
            for row in db.scalars(
                select(Entity.canonical_name)
                .join(ArticleEntity, ArticleEntity.entity_id == Entity.id)
                .where(ArticleEntity.article_id == article.id)
            ).all()
        ]
        return {
            "article_id": int(article.id),
            "title": article.title,
            "url": article.url,
            "source": source.name if source is not None else None,
            "published_at": article.published_at.isoformat() if article.published_at else None,
            "summary": article.summary_zh or article.summary,
            "key_points": article.key_points or [],
            "category": article.category,
            "tags": article.tags or [],
            "final_score": float(article.final_score) if article.final_score is not None else None,
            "entities": entity_names,
            "event_id": article.event_id,
        }


def search_knowledge(query: str, limit: int = 5, status: str = "active") -> dict[str, Any]:
    """检索知识条目（标题匹配），返回状态、置信度与引用数。"""
    limit = max(1, min(int(limit), 10))
    with SessionLocal() as db:
        stmt = select(KnowledgeItem).order_by(KnowledgeItem.updated_at.desc(), KnowledgeItem.id.desc())
        if query:
            stmt = stmt.where(KnowledgeItem.title.ilike(f"%{query}%"))
        if status:
            stmt = stmt.where(KnowledgeItem.status == status)
        items = db.scalars(stmt.limit(limit)).all()
        counts = (
            dict(
                db.execute(
                    select(KnowledgeCitation.knowledge_item_id, func.count())
                    .where(KnowledgeCitation.knowledge_item_id.in_([item.id for item in items]))
                    .group_by(KnowledgeCitation.knowledge_item_id)
                ).all()
            )
            if items
            else {}
        )
        return {
            "query": query,
            "items": [
                {
                    "id": int(item.id),
                    "title": item.title,
                    "kind": item.kind,
                    "status": item.status,
                    "content": (item.content or "")[:1200],
                    "confidence": float(item.confidence) if item.confidence is not None else None,
                    "citation_count": int(counts.get(item.id, 0)),
                }
                for item in items
            ],
        }


def get_trend_overview(days: int = 7, limit: int = 5) -> dict[str, Any]:
    """返回最近有指标日期的热门主题与最新趋势信号（含证据 article_id）。"""
    days = max(1, min(int(days), 90))
    limit = max(1, min(int(limit), 10))
    with SessionLocal() as db:
        latest = db.scalar(select(func.max(TopicMetricDaily.metric_date)))
        if latest is None:
            return {"latest_metric_date": None, "top_topics": [], "signals": []}
        topics = db.execute(
            select(TopicMetricDaily, Topic)
            .join(Topic, Topic.id == TopicMetricDaily.topic_id)
            .where(TopicMetricDaily.metric_date == latest)
            .order_by(TopicMetricDaily.heat_score.desc())
            .limit(limit)
        ).all()
        signals = db.scalars(select(TrendSignal).order_by(TrendSignal.id.desc()).limit(limit)).all()
        return {
            "latest_metric_date": latest.isoformat(),
            "window_days": days,
            "top_topics": [
                {
                    "topic_id": int(row.topic_id),
                    "topic": topic.name,
                    "heat_score": float(row.heat_score or 0),
                    "event_count": int(row.event_count or 0),
                    "growth_rate_7d": float(row.growth_rate_7d) if row.growth_rate_7d is not None else None,
                }
                for row, topic in topics
            ],
            "signals": [
                {
                    "id": int(signal.id),
                    "trend_type": signal.trend_type,
                    "period_start": signal.period_start.isoformat(),
                    "period_end": signal.period_end.isoformat(),
                    "explanation": signal.explanation,
                    "evidence": signal.evidence or [],
                }
                for signal in signals
            ],
        }


def list_sources() -> dict[str, Any]:
    """列出已启用信源（名称、类型、等级、采集间隔）。"""
    with SessionLocal() as db:
        rows = db.scalars(select(Source).where(Source.enabled.is_(True)).order_by(Source.credibility_tier, Source.id)).all()
        return {
            "total": len(rows),
            "items": [
                {
                    "id": int(source.id),
                    "name": source.name,
                    "source_type": source.source_type,
                    "credibility_tier": int(source.credibility_tier),
                    "fetch_interval_minutes": int(source.fetch_interval_minutes),
                }
                for source in rows
            ],
        }


def build_server() -> Any:
    """构造 MCP Server（stdio 传输由入口脚本负责）。"""
    from mcp.server.mcpserver import MCPServer

    server = MCPServer(
        name="ai-radar",
        version="0.1.0",
        instructions=(
            "AI Radar 资讯情报只读工具集：检索文章、读取文章详情、检索知识条目、"
            "查询趋势概览与信源清单。所有结论请附返回结果中的 article_id/URL。"
        ),
    )
    for tool in (search_articles, get_article, search_knowledge, get_trend_overview, list_sources):
        server.add_tool(tool)
    return server
