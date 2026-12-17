"""资讯与文章接口（DEVELOPMENT_PLAN §7.2）。"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.agents.report import ReportAgent, find_article_interpretation_report
from app.agents.reviewer import ReviewerAgent
from app.core.config import get_settings
from app.core.llm import LLMClient
from app.core.observability import get_tracer, trace_id_for_run, trace_scope
from app.core.security import require_editor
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
    User,
)
from app.db.session import get_db
from app.runtime.context import AgentContext
from app.runtime.errors import AgentError
from app.services.interpretation import INTERPRET_REPORT_PREFIX, parse_interpretation_markdown
from app.services.recommendations import build_recommendation
from app.services.runs import create_run
from app.services.scoring import THRESHOLD_FEATURED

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


@router.get("/recommended")
def list_recommended_articles(
    limit: int = Query(default=10, ge=1, le=50),
    min_score: float = Query(default=THRESHOLD_FEATURED, ge=0, le=100),
    days: int = Query(default=7, ge=0, le=365, description="按发布时间/分析时间筛选最近 N 天；0=不限"),
    category: str | None = None,
    source_id: int | None = None,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """重点推荐列表（FR-RPT-01）：默认 final_score ≥ 75 且最近 7 天，附可解释推荐理由。"""
    conditions = [
        Article.duplicate_of.is_(None),
        Article.status.in_(("analyzed", "reviewed")),
        Article.final_score.is_not(None),
        Article.final_score >= min_score,
    ]
    if category:
        conditions.append(Article.category == category)
    if source_id:
        conditions.append(Article.source_id == source_id)
    if days > 0:
        cutoff = datetime.now(UTC) - timedelta(days=days)
        conditions.append(func.coalesce(Article.published_at, Article.analyzed_at) >= cutoff)

    total = db.scalar(select(func.count()).select_from(Article).where(*conditions)) or 0
    rows = db.execute(
        select(Article, Source, Event)
        .join(Source, Source.id == Article.source_id)
        .outerjoin(Event, Event.id == Article.event_id)
        .where(*conditions)
        .order_by(Article.final_score.desc().nullslast(), Article.published_at.desc().nullslast(), Article.id.desc())
        .limit(limit)
    ).all()

    ids = [int(article.id) for article, _, _ in rows]
    latest_interpretation: dict[int, int] = {}
    if ids:
        latest_interpretation = {
            int(article_id): int(report_id)
            for article_id, report_id in db.execute(
                select(ReportCitation.article_id, func.max(Report.id))
                .join(Report, Report.id == ReportCitation.report_id)
                .where(
                    ReportCitation.article_id.in_(ids),
                    Report.report_type == "custom",
                    Report.title.like(f"{INTERPRET_REPORT_PREFIX}%"),
                )
                .group_by(ReportCitation.article_id)
            ).all()
        }

    items: list[dict[str, Any]] = []
    for article, source, event in rows:
        item = article_to_dict(article, source)
        recommendation = build_recommendation(
            final_score=float(article.final_score) if article.final_score is not None else None,
            importance_score=float(article.importance_score) if article.importance_score is not None else None,
            novelty_score=float(article.novelty_score) if article.novelty_score is not None else None,
            source_name=source.name,
            credibility_tier=int(source.credibility_tier),
            event_status=event.verification_status if event else None,
            event_article_count=int(event.article_count) if event is not None and event.article_count is not None else None,
        )
        item.update(
            {
                "event": (
                    {
                        "id": event.id,
                        "title": event.title,
                        "verification_status": event.verification_status,
                        "article_count": event.article_count,
                        "source_count": event.source_count,
                    }
                    if event
                    else None
                ),
                "recommendation": recommendation,
                "interpretation_report_id": latest_interpretation.get(int(article.id)),
            }
        )
        items.append(item)
    return {
        "items": items,
        "total": int(total),
        "limit": limit,
        "min_score": min_score,
        "days": days,
        "featured_threshold": THRESHOLD_FEATURED,
    }


@router.get("/{article_id}/interpretation")
def get_article_interpretation(article_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    """获取文章最近一次单条解读（FR-RPT-01）。"""
    article = db.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="article not found")
    report = find_article_interpretation_report(db, article_id)
    if report is None:
        raise HTTPException(status_code=404, detail="尚未生成该文章的解读")
    interpretation = parse_interpretation_markdown(report.content_md)
    if interpretation is None:
        raise HTTPException(status_code=500, detail="解读内容格式无法解析")
    generation_method = interpretation.pop("generation_method", "llm")
    citations = [
        {
            "ref_no": citation.ref_no,
            "article_id": cited.id,
            "title": cited.title,
            "url": cited.url,
            "published_at": cited.published_at.isoformat() if cited.published_at else None,
        }
        for citation, cited in db.execute(
            select(ReportCitation, Article)
            .join(Article, Article.id == ReportCitation.article_id)
            .where(ReportCitation.report_id == report.id)
            .order_by(ReportCitation.ref_no)
        ).all()
    ]
    return {
        "article_id": article_id,
        "report_id": int(report.id),
        "status": report.status,
        "report_type": report.report_type,
        "title": report.title,
        "agent_run_id": report.agent_run_id,
        "period_start": report.period_start.isoformat() if report.period_start else None,
        "period_end": report.period_end.isoformat() if report.period_end else None,
        "created_at": _iso(report.created_at),
        "generation_method": generation_method,
        "interpretation": interpretation,
        "content_md": report.content_md,
        "citations": citations,
    }


@router.post("/{article_id}/interpret")
def interpret_article(
    article_id: int,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """生成文章单条解读（FR-RPT-01）：强模型基于已入库材料生成，写入 reports(custom) 并做引用规则校验。"""
    article = db.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="article not found")
    if article.duplicate_of is not None:
        raise HTTPException(status_code=409, detail="该文章为重复条目，不可解读")
    if article.status not in ("analyzed", "reviewed"):
        raise HTTPException(status_code=409, detail=f"文章状态为 {article.status}，仅 analyzed/reviewed 可解读")

    settings = get_settings()
    run = create_run(
        db,
        goal=f"单条资讯解读：{article.title[:200]}",
        trigger_type="user",
        user_id=int(user.id),
        settings=settings,
    )
    run.status = "running"
    run.started_at = datetime.now(UTC)
    tracer = get_tracer(settings)
    trace_id = trace_id_for_run(run.id, settings)
    run.langfuse_trace_id = trace_id
    db.commit()
    root_meta = {
        "run_id": run.id,
        "trigger_type": "user",
        "intent": "report",
        "action": "interpret_article",
        "article_id": article_id,
        "goal": run.goal[:300],
        "token_budget": run.token_budget,
        "max_steps": 10,
    }
    root = tracer.span(trace_id, f"run:{run.id}:report", input={"goal": run.goal[:300]}, metadata=root_meta)
    ctx = AgentContext(
        agent_name="report",
        goal=run.goal,
        run_id=run.id,
        token_budget=int(run.token_budget or settings.default_token_budget),
        max_steps=10,
        params={"article_id": article_id},
        db=db,
    )
    llm = LLMClient(settings)
    agent = ReportAgent(settings=settings, llm=llm)
    reviewer = ReviewerAgent(settings=settings, llm=llm)
    result: dict[str, Any] | None = None
    review_result: dict[str, Any] | None = None
    try:
        with trace_scope(trace_id, run_id=run.id, agent="report", stage="interpret_article"):
            result = agent.run(ctx, action="interpret_article")
            reviewer_ctx = AgentContext(
                agent_name="reviewer",
                goal=ctx.goal,
                run_id=run.id,
                token_budget=ctx.token_budget,
                max_steps=10,
                params={
                    "target_type": "report",
                    "target_id": result["report_id"],
                    "check_types": ["citation_check"],
                },
                db=db,
            )
            review_result = reviewer.run(reviewer_ctx, action="review")
        run.status, run.error = "succeeded", None
    except AgentError as exc:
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
                "report_id": (result or {}).get("report_id"),
                "interpretation_recommendation": ((result or {}).get("interpretation") or {}).get("recommendation"),
                "citations": len((result or {}).get("citations") or []),
                "generation_method": (result or {}).get("generation_method"),
            },
            metadata={
                **root_meta,
                "status": run.status,
                "tokens_used": int(run.tokens_used or 0),
                "error": (run.error or "")[:300] or None,
            },
            level="ERROR" if failed else "DEFAULT",
            status_message=(run.error or None) if failed else None,
        ).end()
        tracer.flush()

    assert result is not None
    if review_result is not None:
        result["status"] = review_result.get("target_status", result["status"])
        result["review"] = {"verdict": review_result.get("verdict"), "checks": review_result.get("checks")}
    result["run_id"] = int(run.id)
    return result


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
