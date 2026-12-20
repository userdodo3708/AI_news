"""Knowledge Agent（DEVELOPMENT_PLAN §6.2.4 / §6.3 / §6.6）。

职责：文章入库后的知识层工作——事件聚类与合并、主题归并、实体归一、知识条目沉淀与时效处理。
v1 采用确定性规则（向量 + 标题/实体重叠 + 来源等级/时间），仅在「同实体同主题但内容不同且
来源等级与时间接近」的冲突场景调用中档模型做语义判定（失败时保守跳过，不编造）。
"""

from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import jieba
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.embeddings import EmbeddingClient, EmbeddingError
from app.core.llm import LLMClient, LLMError, extract_json
from app.core.observability import current_scope, get_tracer
from app.db.models import (
    Article,
    ArticleChunk,
    ArticleEntity,
    ArticleTopic,
    Entity,
    EntityRelation,
    Event,
    KnowledgeCitation,
    KnowledgeItem,
    Source,
    Topic,
)
from app.prompts.knowledge import CONFLICT_JUDGE_SYSTEM, ENTITY_MERGE_SYSTEM, PROMPT_VERSION
from app.runtime.context import AgentContext
from app.runtime.errors import AgentError, AgentNotImplementedError, BudgetExceeded, MaxStepsExceeded
from app.runtime.recorder import record_step
from app.services.evaluation import cosine_similarity
from app.services.topic_discovery import discover_topic_clusters, emerging_from_windows

logger = logging.getLogger(__name__)

CATEGORY_TO_EVENT_TYPE = {
    "model": "model_release",
    "paper": "paper",
    "open_source": "open_source",
    "funding": "funding",
    "policy": "policy",
    "tool": "product",
    "application": "product",
    "infra": "product",
    "research": "paper",
    "other": "other",
}

_STOP_TOKENS = {
    "the", "a", "an", "and", "or", "of", "for", "to", "in", "on", "with", "is", "are", "new",
    "ai", "how", "why", "what", "this", "that", "from", "at", "by", "as", "its", "we",
    "的", "了", "是", "在", "和", "与", "及", "或", "一个", "一种",
}


def normalize_key(text: str) -> str:
    """实体/标题归一化：小写、去空白与常见分隔符。"""
    return "".join(ch for ch in (text or "").lower() if ch.isalnum())


def title_tokens(title: str) -> set[str]:
    tokens = {token.strip().lower() for token in jieba.cut(title or "") if token.strip()}
    return {t for t in tokens if len(t) >= 2 and t not in _STOP_TOKENS and any(ch.isalnum() for ch in t)}


def jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def overlap_ratio(left: set[int], right: set[int]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / min(len(left), len(right))


def mean_vector(vectors: list[list[float]]) -> list[float] | None:
    if not vectors:
        return None
    dim = len(vectors[0])
    if dim == 0 or any(len(v) != dim for v in vectors):
        return None
    totals = [0.0] * dim
    for vec in vectors:
        for idx, value in enumerate(vec):
            totals[idx] += float(value)
    return [value / len(vectors) for value in totals]


def verification_status(pairs: list[tuple[int, int]]) -> str:
    """按 (source_id, credibility_tier) 判定事件证实状态（§6.2.4 待证实规则）。"""
    first_hand = {source_id for source_id, tier in pairs if tier <= 2}
    if not first_hand:
        return "unverified"
    return "confirmed" if len(first_hand) >= 2 else "corroborated"


def topic_slug(name: str) -> str:
    raw = (name or "").strip().lower()
    if not raw:
        return ""
    slug = "".join(ch if (ch.isalnum() or ch in "-_") else "-" for ch in raw.replace(" ", "-"))
    slug = "-".join(part for part in slug.split("-") if part)
    if not slug:
        slug = "topic-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]
    return slug[:64]


def event_type_for(category: str | None) -> str:
    return CATEGORY_TO_EVENT_TYPE.get((category or "other").lower(), "other")


@dataclass
class _EventState:
    event: Event
    article_ids: set[int] = field(default_factory=set)
    source_tiers: list[tuple[int, int]] = field(default_factory=list)  # (source_id, tier)
    entity_ids: set[int] = field(default_factory=set)
    title_tokens: set[str] = field(default_factory=set)


class KnowledgeAgent:
    name = "knowledge"

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        llm: Any = None,
        embeddings: Any = None,
        sleep: Any = time.sleep,
    ) -> None:
        self.settings = settings or get_settings()
        self.llm = llm or LLMClient(self.settings)
        self._embeddings = embeddings
        self._sleep = sleep

    @property
    def embeddings(self) -> Any:
        if self._embeddings is None:
            self._embeddings = EmbeddingClient(self.settings, sleep=self._sleep)
        return self._embeddings

    def run(self, ctx: AgentContext, action: str = "ingest", **_: Any) -> dict[str, Any]:
        if ctx.db is None:
            raise AgentError("数据库会话不可用")
        if action == "ingest":
            return self._ingest(ctx)
        if action == "reconcile":
            return self._reconcile(ctx)
        if action == "discover_topics":
            return self._discover_topics(ctx)
        raise AgentNotImplementedError(f"knowledge 不支持动作 {action!r}（订阅追踪属三期）")

    # ------------------------------------------------------------------ ingest
    def _ingest(self, ctx: AgentContext) -> dict[str, Any]:
        db = ctx.db
        params = ctx.params or {}
        limit = int(params.get("limit") or 30)
        min_score = float(params.get("min_score") or 40)
        articles = self._select_articles(db, params, limit, min_score)
        return self._ingest_batch(ctx, articles)

    def _ingest_batch(self, ctx: AgentContext, articles: list[Article]) -> dict[str, Any]:
        db = ctx.db
        settings = self.settings
        sources = {int(s.id): s for s in db.scalars(select(Source)).all()}

        cutoff = datetime.now(UTC) - timedelta(days=settings.event_active_window_days)
        states = self._load_event_states(db, cutoff)

        created_events: set[int] = set()
        merged = 0
        topics_linked = 0
        knowledge_created = 0
        knowledge_superseded = 0
        knowledge_disputed = 0
        unverified: set[int] = set()
        processed: list[Article] = []
        entity_ids: set[int] = set()

        for article in articles:
            if ctx.step_no >= ctx.max_steps:
                raise MaxStepsExceeded(f"节点 knowledge 超过最大步数 {ctx.max_steps}")
            if ctx.tokens_used >= ctx.token_budget:
                raise BudgetExceeded(f"任务 token 预算耗尽（已用 {ctx.tokens_used}）")
            source = sources.get(int(article.source_id))
            if source is None:
                continue
            vector = self._article_vector(db, int(article.id))
            article_entity_ids = self._article_entity_ids(db, int(article.id))
            tokens = title_tokens(article.title)

            state: _EventState | None = None
            already_assigned = False
            if article.event_id is not None:
                state = next((item for item in states if int(item.event.id) == int(article.event_id)), None)
                if state is None:
                    event = db.get(Event, int(article.event_id))
                    if event is not None:
                        state = _EventState(event=event, title_tokens=title_tokens(event.title))
                        states.append(state)
                already_assigned = state is not None
            if state is None:
                state, _ = self._match_event(states, article, vector, tokens, article_entity_ids, source)
            if state is None:
                event = self._create_event(article, vector, source, int(source.id))
                db.add(event)
                db.flush()
                state = _EventState(
                    event=event,
                    article_ids={int(article.id)},
                    source_tiers=[(int(source.id), int(source.credibility_tier))],
                    entity_ids=set(article_entity_ids),
                    title_tokens=tokens,
                )
                states.append(state)
                created_events.add(int(event.id))
                action = "created"
            elif not already_assigned:
                action = "merged"
                merged += 1
                self._merge_into_event(db, state, article, vector, source, article_entity_ids, tokens)
            else:
                action = "unchanged"
            article.event_id = state.event.id
            processed.append(article)
            entity_ids |= article_entity_ids

            topics_linked += self._link_topics(db, article)
            event = state.event
            if event.verification_status == "unverified":
                unverified.add(int(event.id))
            if float(article.final_score or 0) >= settings.knowledge_min_score:
                outcome = self._write_knowledge(ctx, db, article, event, source)
                if outcome.get("action") == "created":
                    knowledge_created += 1
                elif outcome.get("action") == "superseded":
                    knowledge_created += 1
                    knowledge_superseded += 1
                elif outcome.get("action") == "disputed":
                    knowledge_created += 1
                    knowledge_disputed += 1
                if outcome.get("error"):
                    logger.info("knowledge 写入跳过 article=%s: %s", article.id, outcome["error"])
            record_step(
                db,
                ctx.run_id,
                agent_name="knowledge",
                tool_name="ingest_article",
                input={"article_id": int(article.id)},
                output={
                    "event_id": int(event.id),
                    "action": action,
                    "topics_linked": topics_linked,
                    "verification_status": event.verification_status,
                },
            )
            ctx.step_no += 1

        entities_merged = self._merge_entities(db, entity_ids, ctx=ctx)
        db.commit()

        scope = current_scope()
        tracer = get_tracer(settings)
        if scope and scope.trace_id and tracer.enabled:
            tracer.span(
                scope.trace_id,
                "knowledge.event_cluster",
                input={"articles": len(processed), "window_days": settings.event_active_window_days},
                output={
                    "events_created": len(created_events),
                    "events_merged": merged,
                    "unverified_events": sorted(unverified),
                },
                metadata={
                    "run_id": ctx.run_id,
                    "articles": len(processed),
                    "events_created": len(created_events),
                    "events_merged": merged,
                    "unverified_events": len(unverified),
                    "merge_threshold": settings.event_merge_similarity,
                    "prompt_version": PROMPT_VERSION,
                },
            ).end()
            tracer.span(
                scope.trace_id,
                "knowledge.topic_assign",
                output={"article_topics": topics_linked},
                metadata={"run_id": ctx.run_id, "article_topics": topics_linked},
            ).end()
            tracer.span(
                scope.trace_id,
                "knowledge.write_item",
                output={
                    "created": knowledge_created,
                    "superseded": knowledge_superseded,
                    "disputed": knowledge_disputed,
                },
                metadata={
                    "run_id": ctx.run_id,
                    "created": knowledge_created,
                    "superseded": knowledge_superseded,
                    "disputed": knowledge_disputed,
                    "min_score": settings.knowledge_min_score,
                    "prompt_version": PROMPT_VERSION,
                },
            ).end()
            tracer.span(
                scope.trace_id,
                "knowledge.entity_merge",
                output={"merged": entities_merged},
                metadata={
                    "run_id": ctx.run_id,
                    "merged": entities_merged,
                    "vector_similarity": settings.entity_merge_similarity,
                    "auto_similarity": settings.entity_merge_auto_similarity,
                    "llm_confirm": settings.entity_merge_llm_confirm,
                    "prompt_version": PROMPT_VERSION,
                },
            ).end()

        return {
            "articles": len(processed),
            "events_created": len(created_events),
            "events_merged": merged,
            "topics_linked": topics_linked,
            "knowledge_created": knowledge_created,
            "knowledge_superseded": knowledge_superseded,
            "knowledge_disputed": knowledge_disputed,
            "entities_merged": entities_merged,
            "unverified_events": sorted(unverified),
        }

    # --------------------------------------------------------------- reconcile
    def _reconcile(self, ctx: AgentContext) -> dict[str, Any]:
        """知识时效复核。

        - 全量模式（无目标参数）：过期检查全部 active 知识条目 + 实体归一（最多 500 个）；
        - 定向模式（订阅触发，TD-D24）：传入 article_ids / entity_ids / topic_ids 时，
          先对命中文档执行幂等入库（事件/主题/知识冲突判定），再仅对目标实体/主题范围内的
          知识条目做过期检查，最后对目标实体做归一合并。
        """
        db = ctx.db
        now = datetime.now(UTC)
        params = ctx.params or {}
        article_ids = [
            int(value) for value in (params.get("article_ids") or []) if str(value).isdigit() and int(value) > 0
        ][:20]
        entity_ids = {
            int(value) for value in (params.get("entity_ids") or []) if str(value).isdigit() and int(value) > 0
        }
        topic_ids = {
            int(value) for value in (params.get("topic_ids") or []) if str(value).isdigit() and int(value) > 0
        }

        if article_ids or entity_ids or topic_ids:
            articles = self._target_articles(db, article_ids, entity_ids, topic_ids, limit=20)
            target_article_ids = [int(article.id) for article in articles]
            ingest_summary = self._ingest_batch(ctx, articles) if articles else None
            for article_id in target_article_ids:
                entity_ids |= self._article_entity_ids(db, article_id)
                topic_ids |= self._article_topic_ids(db, article_id)
            scope_clauses = []
            if entity_ids:
                scope_clauses.append(KnowledgeItem.entity_id.in_(entity_ids))
            if topic_ids:
                scope_clauses.append(KnowledgeItem.topic_id.in_(topic_ids))
            expired = []
            if scope_clauses:
                expired = db.execute(
                    select(KnowledgeItem).where(
                        KnowledgeItem.status == "active",
                        KnowledgeItem.valid_to.is_not(None),
                        KnowledgeItem.valid_to < now,
                        or_(*scope_clauses),
                    )
                ).scalars().all()
            for item in expired:
                item.status = "outdated"
                item.updated_at = now
            merged = self._merge_entities(db, entity_ids, ctx=ctx)
            db.commit()
            result = {
                "mode": "targeted",
                "articles": len(articles),
                "expired_knowledge": len(expired),
                "entities_merged": merged,
                "ingest": ingest_summary or {},
            }
            record_step(
                db,
                ctx.run_id,
                agent_name="knowledge",
                tool_name="reconcile_targets",
                input={
                    "article_ids": article_ids,
                    "entity_ids": sorted(entity_ids),
                    "topic_ids": sorted(topic_ids),
                },
                output={
                    "articles": len(articles),
                    "expired_knowledge": len(expired),
                    "entities_merged": merged,
                    "knowledge_created": int((ingest_summary or {}).get("knowledge_created") or 0),
                },
            )
            ctx.step_no += 1
            return result

        expired = db.execute(
            select(KnowledgeItem).where(
                KnowledgeItem.status == "active",
                KnowledgeItem.valid_to.is_not(None),
                KnowledgeItem.valid_to < now,
            )
        ).scalars().all()
        for item in expired:
            item.status = "outdated"
            item.updated_at = now
        entity_ids = set(
            db.scalars(select(Entity.id).where(Entity.merged_into.is_(None)).order_by(Entity.id).limit(500)).all()
        )
        merged = self._merge_entities(db, entity_ids, ctx=ctx)
        db.commit()
        record_step(
            db,
            ctx.run_id,
            agent_name="knowledge",
            tool_name="reconcile",
            output={"expired_knowledge": len(expired), "entities_merged": merged},
        )
        ctx.step_no += 1
        return {"mode": "full", "expired_knowledge": len(expired), "entities_merged": merged}

    def _target_articles(
        self,
        db: Session,
        article_ids: list[int],
        entity_ids: set[int],
        topic_ids: set[int],
        *,
        limit: int = 20,
    ) -> list[Article]:
        """定向复核的候选文章：优先显式 article_ids；否则按目标实体/主题取近期高分文章。"""
        base = select(Article).where(
            Article.status.in_(("analyzed", "reviewed")),
            Article.duplicate_of.is_(None),
        )
        if article_ids:
            stmt = base.where(Article.id.in_(article_ids)).order_by(Article.id).limit(max(1, limit))
            return list(db.scalars(stmt).all())
        clauses = []
        if entity_ids:
            clauses.append(
                Article.id.in_(select(ArticleEntity.article_id).where(ArticleEntity.entity_id.in_(entity_ids)))
            )
        if topic_ids:
            clauses.append(
                Article.id.in_(select(ArticleTopic.article_id).where(ArticleTopic.topic_id.in_(topic_ids)))
            )
        if not clauses:
            return []
        cutoff = datetime.now(UTC) - timedelta(days=max(7, int(self.settings.event_active_window_days)))
        stmt = (
            base.where(
                or_(*clauses),
                Article.final_score >= self.settings.knowledge_min_score,
                func.coalesce(Article.analyzed_at, Article.published_at, Article.created_at) >= cutoff,
            )
            .order_by(Article.final_score.desc(), Article.id.desc())
            .limit(max(1, limit))
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def _article_topic_ids(db: Session, article_id: int) -> set[int]:
        return {int(row) for row in db.scalars(select(ArticleTopic.topic_id).where(ArticleTopic.article_id == article_id)).all()}

    # ------------------------------------------------------------ discover_topics
    def _discover_topics(self, ctx: AgentContext) -> dict[str, Any]:
        """候选话题发现（TD-D21）：BERTopic/HDBSCAN 优先，缺依赖回退 TF-IDF 确定性聚类。

        只写 `topics`（origin=discovered、status=candidate）与 `article_topics`，不改动文章；
        主题标签由簇内高频词生成，不引入外部知识；`is_emerging` 由近窗口/前窗口文章数判定。
        """
        db = ctx.db
        settings = self.settings
        if ctx.step_no >= ctx.max_steps:
            raise MaxStepsExceeded(f"节点 knowledge 超过最大步数 {ctx.max_steps}")
        params = ctx.params or {}
        now = datetime.now(UTC)
        window_days = int(params.get("window_days") or settings.topic_cluster_window_days)
        min_size = int(params.get("min_size") or settings.topic_cluster_min_size)
        threshold = float(params.get("threshold") or settings.topic_cluster_similarity)
        max_topics = int(params.get("max_topics") or settings.topic_cluster_max_topics)
        limit = int(params.get("limit") or 300)
        cutoff = now - timedelta(days=max(1, window_days))
        articles = list(
            db.scalars(
                select(Article)
                .where(
                    Article.status.in_(("analyzed", "reviewed")),
                    Article.duplicate_of.is_(None),
                    func.coalesce(Article.published_at, Article.analyzed_at) >= cutoff,
                )
                .order_by(Article.final_score.desc(), Article.id)
                .limit(max(1, limit))
            ).all()
        )
        docs = {
            int(article.id): " ".join(
                part
                for part in (
                    article.title or "",
                    article.summary_zh or article.summary or "",
                    " ".join(str(tag) for tag in (article.tags or [])),
                )
                if part
            )
            for article in articles
        }
        clusters, backend = discover_topic_clusters(
            docs,
            backend=settings.topic_cluster_backend,
            threshold=threshold,
            min_size=min_size,
            max_topics=max_topics,
        )
        recent_cutoff = now - timedelta(days=max(1, settings.trend_window_days))
        published_by_id = {
            int(article.id): (article.published_at or article.analyzed_at or now) for article in articles
        }
        created = updated = links = 0
        emerging_labels: list[str] = []
        for cluster in clusters:
            slug = topic_slug(cluster.label)
            if not slug:
                continue
            recent = [aid for aid in cluster.article_ids if published_by_id.get(aid, now) >= recent_cutoff]
            prior = [aid for aid in cluster.article_ids if published_by_id.get(aid, now) < recent_cutoff]
            emerging = emerging_from_windows(recent, prior, min_events=settings.trend_emerging_min_events)
            topic = db.scalar(select(Topic).where(Topic.slug == slug))
            if topic is None:
                topic = Topic(
                    name=cluster.label,
                    slug=slug,
                    keywords=cluster.keywords,
                    origin="discovered",
                    status="candidate",
                    is_emerging=emerging,
                )
                db.add(topic)
                db.flush()
                created += 1
            else:
                keywords = sorted({*(topic.keywords or []), *cluster.keywords})[:12]
                topic.keywords = keywords
                topic.is_emerging = emerging
                if topic.status == "archived":
                    topic.status = "candidate"
                updated += 1
            for article_id in cluster.article_ids:
                existing = db.get(ArticleTopic, (int(article_id), int(topic.id)))
                if existing is None:
                    db.add(
                        ArticleTopic(
                            article_id=int(article_id),
                            topic_id=int(topic.id),
                            score=Decimal(str(round(float(cluster.score), 3))),
                        )
                    )
                    links += 1
            if emerging:
                emerging_labels.append(cluster.label)
        db.commit()
        record_step(
            db,
            ctx.run_id,
            agent_name="knowledge",
            tool_name="discover_topics",
            input={"window_days": window_days, "min_size": min_size, "threshold": threshold},
            output={
                "articles": len(docs),
                "clusters": len(clusters),
                "topics_created": created,
                "topics_updated": updated,
                "article_topics": links,
                "backend": backend,
                "emerging": emerging_labels,
            },
        )
        ctx.step_no += 1
        scope = current_scope()
        tracer = get_tracer(settings)
        if scope and scope.trace_id and tracer.enabled:
            tracer.span(
                scope.trace_id,
                "knowledge.topic_discover",
                input={"articles": len(docs), "window_days": window_days},
                output={"clusters": len(clusters), "created": created, "updated": updated, "links": links},
                metadata={
                    "run_id": ctx.run_id,
                    "backend": backend,
                    "threshold": threshold,
                    "min_size": min_size,
                    "emerging": len(emerging_labels),
                },
            ).end()
        return {
            "articles": len(docs),
            "clusters": len(clusters),
            "topics_created": created,
            "topics_updated": updated,
            "article_topics": links,
            "backend": backend,
            "emerging": emerging_labels,
        }

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _select_articles(db: Session, params: dict[str, Any], limit: int, min_score: float) -> list[Article]:
        stmt = select(Article).where(
            Article.status.in_(("analyzed", "reviewed")),
            Article.duplicate_of.is_(None),
            Article.final_score >= min_score,
        )
        ids = params.get("article_ids")
        if ids:
            stmt = stmt.where(Article.id.in_([int(i) for i in ids]))
        else:
            stmt = stmt.where(Article.event_id.is_(None))
        return list(db.scalars(stmt.order_by(Article.final_score.desc(), Article.id).limit(limit)).all())

    @staticmethod
    def _article_vector(db: Session, article_id: int) -> list[float] | None:
        rows = db.scalars(
            select(ArticleChunk.embedding).where(ArticleChunk.article_id == article_id).order_by(ArticleChunk.chunk_index)
        ).all()
        return mean_vector([list(vec) for vec in rows if vec is not None])

    @staticmethod
    def _article_entity_ids(db: Session, article_id: int) -> set[int]:
        return {int(row) for row in db.scalars(select(ArticleEntity.entity_id).where(ArticleEntity.article_id == article_id)).all()}

    def _load_event_states(self, db: Session, cutoff: datetime) -> list[_EventState]:
        events = db.scalars(
            select(Event)
            .where(Event.status.in_(("active", "cooling")), Event.last_seen_at >= cutoff)
            .order_by(Event.last_seen_at.desc())
            .limit(200)
        ).all()
        if not events:
            return []
        event_ids = [int(e.id) for e in events]
        articles = db.execute(
            select(Article.event_id, Article.id, Article.source_id).where(Article.event_id.in_(event_ids))
        ).all()
        tiers = {int(s.id): int(s.credibility_tier) for s in db.scalars(select(Source)).all()}
        states: dict[int, _EventState] = {
            int(e.id): _EventState(event=e, title_tokens=title_tokens(e.title)) for e in events
        }
        for event_id, article_id, source_id in articles:
            state = states.get(int(event_id))
            if state is None:
                continue
            state.article_ids.add(int(article_id))
            state.source_tiers.append((int(source_id), tiers.get(int(source_id), 4)))
        entity_rows = db.execute(
            select(Article.event_id, ArticleEntity.entity_id)
            .join(ArticleEntity, ArticleEntity.article_id == Article.id)
            .where(Article.event_id.in_(event_ids))
        ).all()
        for event_id, entity_id in entity_rows:
            state = states.get(int(event_id))
            if state is not None:
                state.entity_ids.add(int(entity_id))
        return list(states.values())

    def _match_event(
        self,
        states: list[_EventState],
        article: Article,
        vector: list[float] | None,
        tokens: set[str],
        entity_ids: set[int],
        source: Source,
    ) -> tuple[_EventState | None, bool]:
        best: _EventState | None = None
        best_score = -1.0
        for state in states:
            sim = 0.0
            if vector and state.event.centroid is not None:
                sim = cosine_similarity(vector, list(state.event.centroid))
            title_sim = jaccard(tokens, state.title_tokens)
            entity_sim = overlap_ratio(entity_ids, state.entity_ids)
            matched = (sim >= self.settings.event_merge_similarity and (
                title_sim >= self.settings.event_title_overlap_min or entity_sim >= self.settings.event_entity_overlap_min
            )) or title_sim >= 0.6
            if matched and sim + title_sim > best_score:
                best, best_score = state, sim + title_sim
        return best, best is not None

    def _create_event(self, article: Article, vector: list[float] | None, source: Source, source_id: int) -> Event:  # noqa: ARG002
        seen_at = article.published_at or article.analyzed_at or datetime.now(UTC)
        if seen_at.tzinfo is None:
            seen_at = seen_at.replace(tzinfo=UTC)
        return Event(
            title=(article.title or "")[:300],
            summary=(article.summary_zh or article.summary or "")[:1000],
            event_type=event_type_for(article.category),
            first_seen_at=seen_at,
            last_seen_at=seen_at,
            article_count=1,
            source_count=1,
            verification_status=verification_status([(source_id, int(source.credibility_tier))]),
            canonical_article_id=int(article.id),
            centroid=vector,
        )

    def _merge_into_event(
        self,
        db: Session,
        state: _EventState,
        article: Article,
        vector: list[float] | None,
        source: Source,
        entity_ids: set[int],
        tokens: set[str],
    ) -> None:
        event = state.event
        seen_at = article.published_at or article.analyzed_at or datetime.now(UTC)
        if seen_at.tzinfo is None:
            seen_at = seen_at.replace(tzinfo=UTC)
        count_before = int(event.article_count or 0)
        event.article_count = count_before + 1
        if state.article_ids:
            event.first_seen_at = min(event.first_seen_at, seen_at)
            event.last_seen_at = max(event.last_seen_at, seen_at)
        state.article_ids.add(int(article.id))
        state.source_tiers.append((int(source.id), int(source.credibility_tier)))
        state.entity_ids |= entity_ids
        state.title_tokens |= tokens
        event.source_count = len({source_id for source_id, _ in state.source_tiers})
        event.verification_status = verification_status(state.source_tiers)
        event.centroid = self._incremental_centroid(event.centroid, vector, count_before)

        # canonical：优先一手来源，其次更早发布
        current = db.get(Article, event.canonical_article_id) if event.canonical_article_id else None
        current_tier = 4
        if current is not None:
            current_source = db.get(Source, current.source_id)
            current_tier = int(current_source.credibility_tier) if current_source else 4
        new_tier = int(source.credibility_tier)
        if current is None or new_tier < current_tier or (
            new_tier == current_tier
            and (article.published_at or datetime.now(UTC)) < (current.published_at or datetime.now(UTC))
        ):
            event.canonical_article_id = int(article.id)

    @staticmethod
    def _incremental_centroid(centroid: Any, vector: list[float] | None, count_before: int) -> Any:
        if vector is None:
            return centroid
        if centroid is None or count_before <= 0:
            return vector
        old = list(centroid)
        if len(old) != len(vector):
            return vector
        return [(old[idx] * count_before + vector[idx]) / (count_before + 1) for idx in range(len(vector))]

    def _link_topics(self, db: Session, article: Article) -> int:
        linked = 0
        tags = [str(tag).strip() for tag in (article.tags or []) if str(tag).strip()]
        for tag in tags[: self.settings.topic_max_tags_per_article]:
            slug = topic_slug(tag)
            if not slug:
                continue
            topic = db.scalar(select(Topic).where(Topic.slug == slug))
            if topic is None:
                topic = Topic(name=tag[:200], slug=slug, keywords=[tag], origin="discovered", status="candidate")
                db.add(topic)
                db.flush()
            exists = db.get(ArticleTopic, (int(article.id), int(topic.id)))
            if exists is None:
                db.add(ArticleTopic(article_id=int(article.id), topic_id=int(topic.id), score=Decimal("0.800")))
                linked += 1
        return linked

    # --------------------------------------------------------------- knowledge
    def _write_knowledge(self, ctx: AgentContext, db: Session, article: Article, event: Event, source: Source) -> dict[str, Any]:
        summary_text = (article.summary_zh or article.summary or "").strip()
        if not summary_text:
            return {"action": "skipped", "error": "摘要为空"}
        points = [p for p in (article.key_points or []) if isinstance(p, dict) and p.get("point")]
        unverified = event.verification_status == "unverified"
        kind = "summary" if unverified else "fact"
        body = [summary_text] + [f"- {str(p.get('point'))[:300]}" for p in points[:5]]
        content = "\n".join(body)[:4000]
        if unverified:
            content = "【待证实】" + content
        title = ((event.title or article.title) or "")[:200]
        entity_id, topic_id = self._primary_entity_topic(db, article)

        existing = self._find_existing_item(db, kind, title, entity_id, topic_id)
        if existing is not None and existing.content.strip() == content.strip():
            self._link_citation(db, existing, article, summary_text)
            existing.updated_at = datetime.now(UTC)
            return {"action": "refreshed", "knowledge_item_id": int(existing.id)}

        if existing is not None:
            decision = self._resolve_conflict(ctx, db, existing, source, article, title, content)
            if decision == "complementary":
                self._link_citation(db, existing, article, summary_text)
                existing.updated_at = datetime.now(UTC)
                return {"action": "refreshed", "knowledge_item_id": int(existing.id)}
            item = self._create_item(
                ctx, db, kind, title, content, entity_id, topic_id, article,
                status="disputed" if decision == "disputed" else "active",
                supersedes_id=None if decision == "disputed" else int(existing.id),
            )
            if decision == "disputed":
                existing.status = "disputed"
                existing.updated_at = datetime.now(UTC)
            else:
                existing.status = "superseded"
                existing.valid_to = datetime.now(UTC)
                existing.updated_at = existing.valid_to
            return {"action": "disputed" if decision == "disputed" else "superseded", "knowledge_item_id": int(item.id)}

        # 标题不同的潜在冲突：按同实体/主题 + 向量相似召回 active 条目，再由 LLM 判定矛盾（TD-D23）
        recalled: tuple[KnowledgeItem, float] | None = None
        if self.settings.knowledge_conflict_recall_enabled:
            recalled = self._recall_conflict_candidate(ctx, db, kind, entity_id, topic_id, title, content)
        if recalled is not None:
            candidate, similarity = recalled
            item = self._create_item(
                ctx, db, kind, title, content, entity_id, topic_id, article, status="disputed", supersedes_id=None
            )
            candidate.status = "disputed"
            candidate.updated_at = datetime.now(UTC)
            record_step(
                db,
                ctx.run_id,
                agent_name="knowledge",
                tool_name="conflict_recall",
                input={
                    "article_id": int(article.id),
                    "candidate_id": int(candidate.id),
                    "similarity": round(float(similarity), 4),
                },
                output={"contradict": True, "decision": "disputed", "knowledge_item_id": int(item.id)},
            )
            ctx.step_no += 1
            return {
                "action": "disputed",
                "knowledge_item_id": int(item.id),
                "candidate_id": int(candidate.id),
                "similarity": round(float(similarity), 4),
            }

        item = self._create_item(
            ctx, db, kind, title, content, entity_id, topic_id, article, status="active", supersedes_id=None
        )
        return {"action": "created", "knowledge_item_id": int(item.id)}

    def _create_item(
        self,
        ctx: AgentContext,
        db: Session,
        kind: str,
        title: str,
        content: str,
        entity_id: int | None,
        topic_id: int | None,
        article: Article,
        *,
        status: str,
        supersedes_id: int | None,
    ) -> KnowledgeItem:
        confidence = Decimal("0.400") if kind == "summary" else Decimal("0.750")
        item = KnowledgeItem(
            kind=kind,
            title=title,
            content=content,
            entity_id=entity_id,
            topic_id=topic_id,
            status=status,
            supersedes_id=supersedes_id,
            confidence=confidence,
            created_by_run=ctx.run_id,
        )
        db.add(item)
        db.flush()
        self._link_citation(db, item, article, article.summary_zh or article.summary)
        return item

    def _link_citation(
        self,
        db: Session,
        item: KnowledgeItem,
        article: Article | None,
        summary_text: str | None,
        *,
        fallback_article_id: int | None = None,
    ) -> None:
        article_id = int(article.id) if article is not None else fallback_article_id
        if article_id is None:
            return
        chunk = db.scalar(
            select(ArticleChunk).where(ArticleChunk.article_id == article_id).order_by(ArticleChunk.chunk_index).limit(1)
        )
        quote = None
        if article is not None:
            points = [p for p in (article.key_points or []) if isinstance(p, dict) and p.get("evidence")]
            quote = str(points[0]["evidence"])[:300] if points else (summary_text or "")[:200]
        exists = db.get(KnowledgeCitation, (int(item.id), article_id))
        if exists is None:
            db.add(
                KnowledgeCitation(
                    knowledge_item_id=int(item.id),
                    article_id=article_id,
                    chunk_id=int(chunk.id) if chunk is not None else None,
                    quote=quote,
                    stance="supports",
                )
            )

    def _find_existing_item(
        self, db: Session, kind: str, title: str, entity_id: int | None, topic_id: int | None
    ) -> KnowledgeItem | None:
        stmt = select(KnowledgeItem).where(KnowledgeItem.status.in_(("active", "disputed")), KnowledgeItem.kind == kind)
        stmt = stmt.where(KnowledgeItem.entity_id == entity_id) if entity_id else stmt.where(KnowledgeItem.entity_id.is_(None))
        stmt = stmt.where(KnowledgeItem.topic_id == topic_id) if topic_id else stmt.where(KnowledgeItem.topic_id.is_(None))
        stmt = stmt.where(func.lower(KnowledgeItem.title) == title.lower())
        return db.scalars(stmt.order_by(KnowledgeItem.id.desc()).limit(1)).first()

    def _primary_entity_topic(self, db: Session, article: Article) -> tuple[int | None, int | None]:
        entity_id = db.scalar(
            select(ArticleEntity.entity_id)
            .where(ArticleEntity.article_id == article.id)
            .order_by(ArticleEntity.role.desc(), ArticleEntity.mention_count.desc())
            .limit(1)
        )
        topic_id = db.scalar(
            select(ArticleTopic.topic_id).where(ArticleTopic.article_id == article.id).order_by(ArticleTopic.score.desc()).limit(1)
        )
        return (int(entity_id) if entity_id else None, int(topic_id) if topic_id else None)

    def _resolve_conflict(
        self,
        ctx: AgentContext,
        db: Session,
        existing: KnowledgeItem,
        source: Source,
        article: Article,
        title: str,
        content: str,
    ) -> str:
        """返回 supersede / disputed / complementary。"""
        old_tier, old_at = self._item_strength(db, existing)
        new_tier = int(source.credibility_tier)
        new_at = article.analyzed_at or datetime.now(UTC)
        if new_at.tzinfo is None:
            new_at = new_at.replace(tzinfo=UTC)
        if old_at is not None and old_at.tzinfo is None:
            old_at = old_at.replace(tzinfo=UTC)
        if new_tier < old_tier or (old_at is not None and (new_at - old_at) >= timedelta(days=7)):
            return "supersede"
        contradict = self._judge_conflict(ctx, db, existing, title, content)
        if contradict is True:
            return "disputed"
        return "complementary"

    @staticmethod
    def _item_strength(db: Session, item: KnowledgeItem) -> tuple[int, datetime | None]:
        rows = db.execute(
            select(Source.credibility_tier, Article.analyzed_at)
            .join(KnowledgeCitation, KnowledgeCitation.article_id == Article.id)
            .join(Source, Source.id == Article.source_id)
            .where(KnowledgeCitation.knowledge_item_id == item.id)
        ).all()
        if not rows:
            return 4, None
        tiers = [int(row[0]) for row in rows]
        dates = [row[1] for row in rows if row[1] is not None]
        return min(tiers), max(dates) if dates else None

    def _recall_conflict_candidate(
        self,
        ctx: AgentContext,
        db: Session,
        kind: str,
        entity_id: int | None,
        topic_id: int | None,
        title: str,
        content: str,
    ) -> tuple[KnowledgeItem, float] | None:
        """向量召回候选冲突条目（同实体/主题 active 条目 → 相似度阈值 → LLM 判定矛盾）。

        Embedding 不可用或 LLM 不可用时保守返回 None（不制造 disputed）；最多判定
        `knowledge_conflict_max_candidates` 个候选，全部判为不矛盾则返回 None。
        """
        stmt = select(KnowledgeItem).where(KnowledgeItem.status == "active", KnowledgeItem.kind == kind)
        clauses = []
        if entity_id is not None:
            clauses.append(KnowledgeItem.entity_id == entity_id)
        if topic_id is not None:
            clauses.append(KnowledgeItem.topic_id == topic_id)
        if clauses:
            stmt = stmt.where(or_(*clauses))
        limit = max(1, int(self.settings.knowledge_conflict_candidate_limit))
        candidates = list(
            db.scalars(stmt.order_by(KnowledgeItem.updated_at.desc(), KnowledgeItem.id.desc()).limit(limit)).all()
        )
        if not candidates:
            return None
        texts = [f"{title}\n{content}", *[f"{item.title}\n{item.content}" for item in candidates]]
        try:
            vectors = self.embeddings.embed_texts(texts)
        except EmbeddingError as exc:
            logger.info("知识冲突向量召回跳过（Embedding 不可用）：%s", exc)
            return None
        if len(vectors) != len(texts) or not vectors:
            return None
        new_vector = vectors[0]
        scored: list[tuple[float, KnowledgeItem]] = []
        for candidate, vector in zip(candidates, vectors[1:], strict=False):
            similarity = cosine_similarity(new_vector, vector)
            if similarity >= self.settings.knowledge_conflict_similarity:
                scored.append((similarity, candidate))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        max_candidates = max(1, int(self.settings.knowledge_conflict_max_candidates))
        for similarity, candidate in scored[:max_candidates]:
            contradict = self._judge_conflict(ctx, db, candidate, title, content)
            if contradict is True:
                return candidate, float(similarity)
            if contradict is None:
                return None
        return None

    def _judge_conflict(self, ctx: AgentContext, db: Session, existing: KnowledgeItem, title: str, content: str) -> bool | None:
        available = getattr(self.llm, "available", None)
        if available is None or not available("medium"):
            return None
        payload = (
            f"条目 A（已有，状态 {existing.status}）：\n标题：{existing.title}\n内容：{existing.content[:1200]}\n\n"
            f"条目 B（新证据）：\n标题：{title}\n内容：{content[:1200]}"
        )
        messages = [
            {"role": "system", "content": CONFLICT_JUDGE_SYSTEM},
            {"role": "user", "content": payload},
        ]
        started = time.perf_counter()
        try:
            resp = self.llm.chat("medium", messages, max_tokens=512, temperature=0.0, json_mode=True)
            data = extract_json(resp.text)
        except LLMError as exc:
            record_step(
                db,
                ctx.run_id,
                agent_name="knowledge",
                tool_name="conflict_judge",
                status="error",
                error=str(exc)[:500],
                latency_ms=int((time.perf_counter() - started) * 1000),
            )
            ctx.step_no += 1
            return None
        ctx.tokens_used += resp.tokens_in + resp.tokens_out
        record_step(
            db,
            ctx.run_id,
            agent_name="knowledge",
            tool_name="conflict_judge",
            input={"existing_id": int(existing.id)},
            output={"contradict": bool(data.get("contradict")), "reason": str(data.get("reason") or "")[:300]},
            tokens_in=resp.tokens_in,
            tokens_out=resp.tokens_out,
            latency_ms=int((time.perf_counter() - started) * 1000),
            cost_usd=resp.cost_usd,
        )
        ctx.step_no += 1
        return bool(data.get("contradict")) if "contradict" in data else None

    # ---------------------------------------------------------------- entities
    def _merge_entities(self, db: Session, entity_ids: set[int], *, ctx: AgentContext | None = None) -> int:
        """实体归一：先按规范化 key 精确合并，再做向量相似候选合并（TD-D03）。"""
        if not entity_ids:
            return 0
        merged = self._merge_by_normalized_key(db, entity_ids)
        merged += self._merge_by_vector(db, entity_ids, ctx=ctx)
        if merged:
            db.flush()
        return merged

    def _merge_by_normalized_key(self, db: Session, entity_ids: set[int]) -> int:
        entities = db.scalars(
            select(Entity).where(Entity.id.in_(entity_ids), Entity.merged_into.is_(None)).order_by(Entity.id)
        ).all()
        by_key: dict[str, Entity] = {}
        merged = 0
        for entity in entities:
            key = normalize_key(entity.canonical_name) or normalize_key(entity.name)
            if not key:
                continue
            target = by_key.get(key)
            if target is None:
                by_key[key] = entity
                continue
            if target.id == entity.id:
                continue
            self._merge_one_entity(
                db, source=entity, target=target, audit={"method": "normalized_key", "key": key}
            )
            merged += 1
        return merged

    def _merge_by_vector(self, db: Session, entity_ids: set[int], *, ctx: AgentContext | None = None) -> int:
        """向量相似候选合并：同类型实体余弦 ≥ 阈值，LLM 确认（不可用时仅接受 ≥ 自动阈值）。

        合并结果写入 `target.external_ids.merges`（审计：来源实体、相似度、方式、时间），
        并保留 `source.merged_into` 供回溯；不会删除任何实体行。
        """
        entities = list(
            db.scalars(
                select(Entity)
                .where(Entity.id.in_(entity_ids), Entity.merged_into.is_(None))
                .order_by(Entity.id)
                .limit(max(2, int(self.settings.entity_merge_max_entities)))
            ).all()
        )
        if len(entities) < 2:
            return 0
        names = [entity.canonical_name or entity.name for entity in entities]
        try:
            vectors = self.embeddings.embed_texts(names)
        except EmbeddingError as exc:
            logger.info("实体向量合并跳过（Embedding 不可用）：%s", exc)
            return 0
        if len(vectors) != len(entities):
            return 0
        for entity, vector in zip(entities, vectors, strict=False):
            if vector:
                entity.embedding = [float(value) for value in vector]
        candidates: list[tuple[float, Entity, Entity]] = []
        for index, left in enumerate(entities):
            for right_index in range(index + 1, len(entities)):
                right = entities[right_index]
                if left.entity_type != right.entity_type:
                    continue
                similarity = cosine_similarity(vectors[index], vectors[right_index])
                if similarity >= self.settings.entity_merge_similarity:
                    candidates.append((similarity, left, right))
        candidates.sort(key=lambda item: item[0], reverse=True)
        merged = 0
        consumed: set[int] = set()
        for similarity, left, right in candidates:
            if int(left.id) in consumed or int(right.id) in consumed:
                continue
            confirmed = (
                self._confirm_entity_merge(ctx, db, left, right, similarity)
                if self.settings.entity_merge_llm_confirm
                else similarity >= self.settings.entity_merge_auto_similarity
            )
            if not confirmed:
                continue
            left_strength = (int(left.mention_count or 0), -int(left.id))
            right_strength = (int(right.mention_count or 0), -int(right.id))
            target, source = (left, right) if left_strength >= right_strength else (right, left)
            self._merge_one_entity(
                db, source=source, target=target,
                audit={"method": "vector", "similarity": round(similarity, 4)},
            )
            consumed.add(int(source.id))
            merged += 1
        if merged:
            db.flush()
        return merged

    def _confirm_entity_merge(
        self, ctx: AgentContext | None, db: Session, left: Entity, right: Entity, similarity: float
    ) -> bool:
        """LLM 确认向量候选；不可用/失败时退回「仅高置信自动阈值」保守策略。"""
        auto = similarity >= self.settings.entity_merge_auto_similarity
        if ctx is None:
            return auto
        available = getattr(self.llm, "available", None)
        if available is None or not available("medium"):
            return auto
        payload = (
            f"实体 A：\n名称：{left.canonical_name}\n类型：{left.entity_type}\n别名：{left.aliases or []}\n"
            f"描述：{(left.description or '')[:300]}\n\n"
            f"实体 B：\n名称：{right.canonical_name}\n类型：{right.entity_type}\n别名：{right.aliases or []}\n"
            f"描述：{(right.description or '')[:300]}\n\n向量相似度：{similarity:.4f}"
        )
        messages = [
            {"role": "system", "content": ENTITY_MERGE_SYSTEM},
            {"role": "user", "content": payload},
        ]
        started = time.perf_counter()
        try:
            resp = self.llm.chat("medium", messages, max_tokens=256, temperature=0.0, json_mode=True)
            data = extract_json(resp.text)
        except LLMError as exc:
            record_step(
                db,
                ctx.run_id,
                agent_name="knowledge",
                tool_name="entity_merge_judge",
                status="error",
                error=str(exc)[:500],
                latency_ms=int((time.perf_counter() - started) * 1000),
            )
            ctx.step_no += 1
            return auto
        ctx.tokens_used += resp.tokens_in + resp.tokens_out
        record_step(
            db,
            ctx.run_id,
            agent_name="knowledge",
            tool_name="entity_merge_judge",
            input={"left_id": int(left.id), "right_id": int(right.id), "similarity": round(similarity, 4)},
            output={"same_entity": bool(data.get("same_entity")), "reason": str(data.get("reason") or "")[:300]},
            tokens_in=resp.tokens_in,
            tokens_out=resp.tokens_out,
            latency_ms=int((time.perf_counter() - started) * 1000),
            cost_usd=resp.cost_usd,
        )
        ctx.step_no += 1
        if "same_entity" not in data:
            return auto
        return bool(data.get("same_entity"))

    def _merge_one_entity(
        self, db: Session, *, source: Entity, target: Entity, audit: dict[str, Any] | None = None
    ) -> None:
        for link in db.scalars(select(ArticleEntity).where(ArticleEntity.entity_id == source.id)).all():
            existing = db.get(ArticleEntity, (int(link.article_id), int(target.id)))
            if existing is not None:
                existing.mention_count = int(existing.mention_count or 0) + int(link.mention_count or 0)
                db.delete(link)
            else:
                link.entity_id = int(target.id)
        for relation in db.scalars(
            select(EntityRelation).where(
                (EntityRelation.subject_id == source.id) | (EntityRelation.object_id == source.id)
            )
        ).all():
            subject_id = int(target.id) if int(relation.subject_id) == int(source.id) else int(relation.subject_id)
            object_id = int(target.id) if int(relation.object_id) == int(source.id) else int(relation.object_id)
            duplicate = db.scalar(
                select(EntityRelation).where(
                    EntityRelation.subject_id == subject_id,
                    EntityRelation.predicate == relation.predicate,
                    EntityRelation.object_id == object_id,
                    EntityRelation.article_id == relation.article_id,
                )
            )
            if duplicate is not None:
                db.delete(relation)
            else:
                relation.subject_id = subject_id
                relation.object_id = object_id
        source.merged_into = int(target.id)
        aliases = {str(alias) for alias in (target.aliases or []) if str(alias).strip()}
        aliases.update({str(alias) for alias in (source.aliases or []) if str(alias).strip()})
        if source.name and source.name != target.canonical_name:
            aliases.add(str(source.name))
        if source.canonical_name != target.canonical_name:
            aliases.add(str(source.canonical_name))
        target.aliases = sorted(aliases)
        target.mention_count = int(target.mention_count or 0) + int(source.mention_count or 0)
        if source.first_seen_at and (target.first_seen_at is None or source.first_seen_at < target.first_seen_at):
            target.first_seen_at = source.first_seen_at
        if source.last_seen_at and (target.last_seen_at is None or source.last_seen_at > target.last_seen_at):
            target.last_seen_at = source.last_seen_at
        source.mention_count = 0
        if audit is not None:
            external = dict(target.external_ids or {})
            merges = [item for item in (external.get("merges") or []) if isinstance(item, dict)]
            merges.append(
                {
                    "entity_id": int(source.id),
                    "name": source.canonical_name,
                    "at": datetime.now(UTC).isoformat(),
                    **audit,
                }
            )
            external["merges"] = merges[-20:]
            target.external_ids = external
