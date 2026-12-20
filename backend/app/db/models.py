"""SQLAlchemy 模型：与项目根目录 schema.sql 一一对应（含评审增补 S1~S10）。

约定：
- 主键 BIGINT 自增；时间字段 timestamptz；枚举用 text + CHECK
- 向量字段统一 Vector(EMBEDDING_DIM)，当前 1024（bge-m3）
- 唯一约束 / 外键 / CHECK 的名称与 schema.sql 保持一致，便于对照
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import EMBEDDING_DIM, Base, Vector

JSONB_EMPTY_OBJ = text("'{}'::jsonb")
JSONB_EMPTY_ARR = text("'[]'::jsonb")
TEXT_ARR_EMPTY = text("'{}'::text[]")


def _pk() -> Mapped[int]:
    return mapped_column(BigInteger, primary_key=True, autoincrement=True)


# ---------------------------------------------------------------------------
# 0. 用户
# ---------------------------------------------------------------------------
class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('admin','editor','viewer')", name="role_valid"),)

    id: Mapped[int] = _pk()
    email: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    display_name: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'viewer'"))
    password_hash: Mapped[str | None] = mapped_column(Text)  # S9
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))  # S9
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


# ---------------------------------------------------------------------------
# 1. 信源与采集
# ---------------------------------------------------------------------------
class Source(Base):
    __tablename__ = "sources"
    __table_args__ = (
        UniqueConstraint("homepage_url", "feed_url"),
        CheckConstraint(
            "source_type IN ('paper','official_blog','github','media','community',"
            "'newsletter','policy','funding','social')",
            name="source_type_valid",
        ),
        CheckConstraint(
            "fetch_method IN ('rss','api','html','playwright','github_api')", name="fetch_method_valid"
        ),
        CheckConstraint("credibility_tier BETWEEN 1 AND 4", name="tier_range"),
    )

    id: Mapped[int] = _pk()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(Text, nullable=False)
    homepage_url: Mapped[str] = mapped_column(Text, nullable=False)
    feed_url: Mapped[str | None] = mapped_column(Text)
    fetch_method: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'en'"))
    credibility_tier: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    source_weight: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, server_default=text("0.5")
    )
    fetch_interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("60"))
    robots_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    store_full_text: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=JSONB_EMPTY_OBJ)
    last_fetched_at: Mapped[datetime | None] = mapped_column()
    last_status: Mapped[str | None] = mapped_column(Text)
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class CrawlRun(Base):
    __tablename__ = "crawl_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('running','success','partial','failed')", name="crawl_run_status_valid"
        ),
    )

    id: Mapped[int] = _pk()
    source_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    agent_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("agent_runs.id", ondelete="SET NULL", use_alter=True, name="fk_crawl_runs_agent_run")
    )
    started_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column()
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'running'"))
    items_found: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    items_new: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    error: Mapped[str | None] = mapped_column(Text)


class RawDocument(Base):
    __tablename__ = "raw_documents"

    id: Mapped[int] = _pk()
    source_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("sources.id"), nullable=False)
    crawl_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("crawl_runs.id", ondelete="SET NULL")
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_url: Mapped[str] = mapped_column(Text, nullable=False)
    url_hash: Mapped[str] = mapped_column(Text, unique=True, nullable=False)  # char(64) 语义等价
    content_hash: Mapped[str | None] = mapped_column(Text)
    simhash: Mapped[int | None] = mapped_column(BigInteger)
    title: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column()
    fetched_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())
    http_status: Mapped[int | None] = mapped_column(Integer)
    snapshot_path: Mapped[str | None] = mapped_column(Text)
    raw_meta: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=JSONB_EMPTY_OBJ)


# ---------------------------------------------------------------------------
# 2. 事件
# ---------------------------------------------------------------------------
class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('model_release','paper','open_source','funding','product',"
            "'policy','partnership','incident','other')",
            name="event_type_valid",
        ),
        CheckConstraint("status IN ('active','cooling','archived')", name="event_status_valid"),
        CheckConstraint(
            "verification_status IN ('unverified','corroborated','confirmed')",
            name="event_verification_valid",
        ),
    )

    id: Mapped[int] = _pk()
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    event_type: Mapped[str | None] = mapped_column(Text)
    first_seen_at: Mapped[datetime] = mapped_column(nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(nullable=False)
    article_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    source_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    heat_score: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, server_default=text("0"))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'active'"))
    verification_status: Mapped[str] = mapped_column(  # S2
        Text, nullable=False, server_default=text("'unverified'")
    )
    canonical_article_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="SET NULL", use_alter=True, name="fk_events_canonical_article")
    )
    centroid: Mapped[Any | None] = mapped_column(Vector(EMBEDDING_DIM))
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


# ---------------------------------------------------------------------------
# 3. 文章
# ---------------------------------------------------------------------------
class Article(Base):
    __tablename__ = "articles"
    __table_args__ = (
        CheckConstraint(
            "category IN ('model','paper','tool','open_source','funding','policy',"
            "'application','infra','research','other')",
            name="category_valid",
        ),
        CheckConstraint(
            "status IN ('pending','analyzed','reviewed','rejected','archived')", name="article_status_valid"
        ),
    )

    id: Mapped[int] = _pk()
    raw_document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("raw_documents.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    source_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("sources.id"), nullable=False)
    event_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("events.id", ondelete="SET NULL"))
    duplicate_of: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("articles.id"))
    url: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    author: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column()
    body_text: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    summary_zh: Mapped[str | None] = mapped_column(Text)
    key_points: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=JSONB_EMPTY_ARR)
    category: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=TEXT_ARR_EMPTY)
    importance_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    novelty_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    credibility_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    final_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pending'"))
    model_version: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(Text)  # S6
    analyzed_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class ArticleChunk(Base):
    __tablename__ = "article_chunks"
    __table_args__ = (UniqueConstraint("article_id", "chunk_index"),)

    id: Mapped[int] = _pk()
    article_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int | None] = mapped_column(Integer)
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBEDDING_DIM))
    embedding_model: Mapped[str | None] = mapped_column(Text)  # S6
    tsv: Mapped[Any | None] = mapped_column(TSVECTOR)


# ---------------------------------------------------------------------------
# 4. 实体与关系
# ---------------------------------------------------------------------------
class Entity(Base):
    __tablename__ = "entities"
    __table_args__ = (
        UniqueConstraint("entity_type", "canonical_name"),
        CheckConstraint(
            "entity_type IN ('company','organization','person','model','product','technology',"
            "'dataset','repo','paper','benchmark','regulation')",
            name="entity_type_valid",
        ),
    )

    id: Mapped[int] = _pk()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_name: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    aliases: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=TEXT_ARR_EMPTY)
    description: Mapped[str | None] = mapped_column(Text)
    external_ids: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=JSONB_EMPTY_OBJ)
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBEDDING_DIM))
    first_seen_at: Mapped[datetime | None] = mapped_column()
    last_seen_at: Mapped[datetime | None] = mapped_column()
    mention_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    merged_into: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("entities.id"))
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class ArticleEntity(Base):
    __tablename__ = "article_entities"
    __table_args__ = (CheckConstraint("role IN ('subject','mentioned','author','competitor')", name="ae_role_valid"),)

    article_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True
    )
    entity_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str | None] = mapped_column(Text)
    mention_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))


class EntityRelation(Base):
    __tablename__ = "entity_relations"
    __table_args__ = (UniqueConstraint("subject_id", "predicate", "object_id", "article_id"),)

    id: Mapped[int] = _pk()
    subject_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False
    )
    predicate: Mapped[str] = mapped_column(Text, nullable=False)
    object_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False
    )
    article_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    valid_from: Mapped[datetime | None] = mapped_column()
    valid_to: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


# ---------------------------------------------------------------------------
# 5. 主题
# ---------------------------------------------------------------------------
class Topic(Base):
    __tablename__ = "topics"
    __table_args__ = (
        CheckConstraint("origin IN ('manual','discovered')", name="topic_origin_valid"),
        CheckConstraint("status IN ('candidate','active','merged','archived')", name="topic_status_valid"),
    )

    id: Mapped[int] = _pk()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    parent_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("topics.id"))
    keywords: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=TEXT_ARR_EMPTY)
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBEDDING_DIM))
    origin: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'manual'"))
    is_emerging: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'active'"))
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class ArticleTopic(Base):
    __tablename__ = "article_topics"

    article_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True
    )
    topic_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True
    )
    score: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))


# ---------------------------------------------------------------------------
# 6. 趋势
# ---------------------------------------------------------------------------
class ExternalSignal(Base):
    __tablename__ = "external_signals"
    __table_args__ = (
        CheckConstraint(
            "signal_type IN ('github_stars','github_forks','hn_points','hn_comments',"
            "'reddit_score','reddit_comments','hf_likes','hf_downloads','arxiv_citations')",
            name="signal_type_valid",
        ),
        CheckConstraint("entity_id IS NOT NULL OR article_id IS NOT NULL", name="signal_target_present"),
    )

    id: Mapped[int] = _pk()
    entity_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("entities.id", ondelete="CASCADE"))
    article_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="CASCADE")
    )
    signal_type: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class TopicMetricDaily(Base):
    __tablename__ = "topic_metrics_daily"

    topic_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True
    )
    metric_date: Mapped[date] = mapped_column(Date, primary_key=True)
    event_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    article_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    weighted_score: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, server_default=text("0"))
    source_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    github_stars_delta: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    discussion_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    heat_score: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, server_default=text("0"))
    growth_rate_7d: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    heat_formula_version: Mapped[str] = mapped_column(  # S3
        Text, nullable=False, server_default=text("'heat_v1'")
    )


class EntityMetricDaily(Base):
    __tablename__ = "entity_metrics_daily"

    entity_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True
    )
    metric_date: Mapped[date] = mapped_column(Date, primary_key=True)
    event_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    article_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    weighted_score: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, server_default=text("0"))
    source_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))  # S4
    github_stars_delta: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    discussion_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))  # S4
    heat_score: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, server_default=text("0"))
    growth_rate_7d: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    heat_formula_version: Mapped[str] = mapped_column(  # S3
        Text, nullable=False, server_default=text("'heat_v1'")
    )


class TrendSignal(Base):
    __tablename__ = "trend_signals"
    __table_args__ = (
        CheckConstraint(
            "trend_type IN ('emerging','surging','declining','co_occurrence')", name="trend_type_valid"
        ),
    )

    id: Mapped[int] = _pk()
    trend_type: Mapped[str] = mapped_column(Text, nullable=False)
    topic_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("topics.id", ondelete="CASCADE"))
    entity_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("entities.id", ondelete="CASCADE")
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    strength: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    explanation: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=JSONB_EMPTY_ARR)
    detector_version: Mapped[str] = mapped_column(  # S3
        Text, nullable=False, server_default=text("'detector_v1'")
    )
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


# ---------------------------------------------------------------------------
# 7. 知识库条目
# ---------------------------------------------------------------------------
class KnowledgeItem(Base):
    __tablename__ = "knowledge_items"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('fact','definition','summary','timeline','comparison')", name="knowledge_kind_valid"
        ),
        CheckConstraint(
            "status IN ('active','outdated','superseded','disputed')", name="knowledge_status_valid"
        ),
    )

    id: Mapped[int] = _pk()
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("entities.id", ondelete="SET NULL"))
    topic_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("topics.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'active'"))
    supersedes_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("knowledge_items.id"))
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    valid_from: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())
    valid_to: Mapped[datetime | None] = mapped_column()
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBEDDING_DIM))
    created_by_run: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("agent_runs.id", ondelete="SET NULL", use_alter=True, name="fk_knowledge_agent_run")
    )
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class KnowledgeCitation(Base):
    __tablename__ = "knowledge_citations"
    __table_args__ = (
        CheckConstraint("stance IN ('supports','contradicts')", name="citation_stance_valid"),
    )

    knowledge_item_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("knowledge_items.id", ondelete="CASCADE"), primary_key=True
    )
    article_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True
    )
    chunk_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("article_chunks.id", ondelete="SET NULL")
    )
    quote: Mapped[str | None] = mapped_column(Text)
    stance: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'supports'"))


# ---------------------------------------------------------------------------
# 8. 报告
# ---------------------------------------------------------------------------
class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint(
            "report_type IN ('daily','weekly','topic','custom')", name="report_type_valid"
        ),
        CheckConstraint(
            "status IN ('draft','reviewing','published','rejected')", name="report_status_valid"
        ),
    )

    id: Mapped[int] = _pk()
    report_type: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    topic_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("topics.id", ondelete="SET NULL"))
    content_md: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'"))
    agent_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("agent_runs.id", ondelete="SET NULL", use_alter=True, name="fk_reports_agent_run")
    )
    published_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class ReportCitation(Base):
    __tablename__ = "report_citations"

    report_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True
    )
    ref_no: Mapped[int] = mapped_column(Integer, primary_key=True)
    article_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )


# ---------------------------------------------------------------------------
# 9. 订阅与通知
# ---------------------------------------------------------------------------
class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('topic','entity','keyword','source')", name="subscription_target_valid"
        ),
        CheckConstraint("channel IN ('in_app','email','webhook')", name="subscription_channel_valid"),
        CheckConstraint(
            "frequency IN ('realtime','daily','weekly')", name="subscription_frequency_valid"
        ),
        CheckConstraint(
            "(target_type = 'topic'   AND topic_id IS NOT NULL) OR "
            "(target_type = 'entity'  AND entity_id IS NOT NULL) OR "
            "(target_type = 'source'  AND source_id IS NOT NULL) OR "
            "(target_type = 'keyword' AND keyword_query IS NOT NULL)",
            name="subscription_target_present",
        ),
    )

    id: Mapped[int] = _pk()
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    target_type: Mapped[str] = mapped_column(Text, nullable=False)
    topic_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("topics.id", ondelete="CASCADE"))
    entity_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("entities.id", ondelete="CASCADE")
    )
    source_id: Mapped[int | None] = mapped_column(  # S1
        BigInteger, ForeignKey("sources.id", ondelete="CASCADE")
    )
    keyword_query: Mapped[str | None] = mapped_column(Text)
    min_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default=text("60"))
    channel: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'in_app'"))
    frequency: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'daily'"))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint("channel IN ('in_app','email','webhook')", name="notification_channel_valid"),
        CheckConstraint(
            "status IN ('pending','sending','sent','failed')", name="notification_status_valid"
        ),
    )

    id: Mapped[int] = _pk()
    subscription_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("subscriptions.id", ondelete="CASCADE"), nullable=False
    )
    article_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="CASCADE")
    )
    event_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("events.id", ondelete="CASCADE"))
    channel: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'in_app'"))  # S10
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pending'"))  # S10
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))  # S10
    error: Mapped[str | None] = mapped_column(Text)  # S10
    sent_at: Mapped[datetime | None] = mapped_column()
    read_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


# ---------------------------------------------------------------------------
# 10. Agent 运行、审计与审核
# ---------------------------------------------------------------------------
class AgentRun(Base):
    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint("trigger_type IN ('user','schedule','subscription')", name="trigger_type_valid"),
        CheckConstraint(
            "status IN ('queued','running','waiting_review','succeeded','failed','cancelled')",
            name="agent_run_status_valid",
        ),
    )

    id: Mapped[int] = _pk()
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    trigger_type: Mapped[str] = mapped_column(Text, nullable=False)
    goal: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'queued'"))
    plan: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    checkpoint: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    token_budget: Mapped[int | None] = mapped_column(Integer)
    max_steps: Mapped[int | None] = mapped_column(Integer)  # S5
    tokens_used: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, server_default=text("0"))
    langfuse_trace_id: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column()
    finished_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class AgentStep(Base):
    __tablename__ = "agent_steps"
    __table_args__ = (
        UniqueConstraint("run_id", "step_no"),
        CheckConstraint(
            "agent_name IN ('orchestrator','collector','analyst','knowledge','trend','report','reviewer')",
            name="agent_name_valid",
        ),
        CheckConstraint("status IN ('ok','error','retried','skipped')", name="agent_step_status_valid"),
    )

    id: Mapped[int] = _pk()
    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False
    )
    step_no: Mapped[int] = mapped_column(Integer, nullable=False)
    agent_name: Mapped[str] = mapped_column(Text, nullable=False)
    tool_name: Mapped[str | None] = mapped_column(Text)
    input: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    tokens_in: Mapped[int | None] = mapped_column(Integer)
    tokens_out: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'ok'"))
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('article','knowledge_item','report','trend_signal')", name="review_target_valid"
        ),
        CheckConstraint(
            "check_type IN ('fact_check','citation_check','dedup_check','human_review')",
            name="review_check_valid",
        ),
        CheckConstraint("verdict IN ('pass','fail','needs_revision')", name="review_verdict_valid"),
        CheckConstraint("reviewer_type IN ('llm','rule','human')", name="reviewer_type_valid"),
    )

    id: Mapped[int] = _pk()
    target_type: Mapped[str] = mapped_column(Text, nullable=False)
    target_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    check_type: Mapped[str] = mapped_column(Text, nullable=False)
    verdict: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    reviewer_type: Mapped[str] = mapped_column(Text, nullable=False)
    reviewer_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    agent_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("agent_runs.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class EvalCase(Base):
    __tablename__ = "eval_cases"
    __table_args__ = (
        CheckConstraint(
            "task_type IN ('summary','classification','entity_extraction','importance_rank','dedup','qa')",
            name="eval_task_type_valid",
        ),
        CheckConstraint("label_source IN ('human','baseline','model')", name="eval_label_source_valid"),
        Index("idx_eval_cases_task_label", "task_type", "label_source"),
    )

    id: Mapped[int] = _pk()
    task_type: Mapped[str] = mapped_column(Text, nullable=False)
    input_ref: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    expected: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    label_source: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'baseline'"))
    labeled_by: Mapped[str | None] = mapped_column(Text)
    labeled_at: Mapped[datetime | None] = mapped_column()
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class EvalResult(Base):
    __tablename__ = "eval_results"

    id: Mapped[int] = _pk()
    eval_case_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("eval_cases.id", ondelete="CASCADE"), nullable=False
    )
    model_version: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    actual: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    score: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())
