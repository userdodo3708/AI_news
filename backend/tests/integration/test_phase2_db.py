"""阶段 2 集成测试（真实 PostgreSQL + FakeLLM）：Knowledge 事件/知识沉淀 + Trend 指标/信号 + 外部信号。"""

from __future__ import annotations

import hashlib
import math
import random
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import delete, select

from app.agents.knowledge import KnowledgeAgent
from app.agents.trend import TrendAgent
from app.collectors.external import capture_external_signals
from app.core.config import Settings
from app.db.models import (
    AgentRun,
    Article,
    ArticleChunk,
    ArticleEntity,
    ArticleTopic,
    Entity,
    Event,
    ExternalSignal,
    KnowledgeCitation,
    KnowledgeItem,
    RawDocument,
    Source,
    Topic,
    TopicMetricDaily,
    TrendSignal,
)
from app.db.session import SessionLocal
from app.pipeline.url import url_hash
from app.runtime.context import AgentContext
from app.services.runs import create_run
from tests.fakes import FakeLLM

pytestmark = pytest.mark.db


def _vector(seed: str) -> list[float]:
    rnd = random.Random(hashlib.sha256(seed.encode()).hexdigest())
    vec = [rnd.gauss(0.0, 1.0) for _ in range(1024)]
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def _settings(**overrides) -> Settings:
    base = {
        "_env_file": None,
        "app_timezone": "Asia/Shanghai",
        "embedding_model": "bge-m3",
        "embedding_dim": 1024,
        "default_token_budget": 60_000,
        "event_merge_similarity": 0.85,
        "knowledge_min_score": 75.0,
        "trend_emerging_min_events": 1,
        "trend_window_days": 7,
    }
    base.update(overrides)
    return Settings(**base)


@pytest.fixture
def phase2_env():
    key = f"p2{uuid.uuid4().hex[:8]}"
    now = datetime.now(UTC)
    with SessionLocal() as db:
        sources = {}
        for tier, weight in ((1, 1.0), (2, 0.7), (3, 0.5)):
            source = Source(
                name=f"T{tier} Source {key}",
                source_type="official_blog" if tier == 1 else "media",
                homepage_url=f"https://{key}.t{tier}.example.com",
                fetch_method="rss",
                language="zh",
                credibility_tier=tier,
                source_weight=weight,
                fetch_interval_minutes=60,
                store_full_text=False,
                enabled=True,
                config={"seed_key": key},
            )
            db.add(source)
            sources[tier] = source
        db.commit()
        for source in sources.values():
            db.refresh(source)

        def add_article(
            tier: int, title: str, content: str, score: float, *, published_at: datetime | None = None
        ) -> Article:
            url = f"https://{key}.example.com/{uuid.uuid4().hex[:8]}"
            doc = RawDocument(
                source_id=sources[tier].id,
                url=url,
                canonical_url=url,
                url_hash=url_hash(url),
                title=title,
                published_at=published_at or now,
                fetched_at=now,
                http_status=200,
                raw_meta={"summary": content[:120]},
            )
            db.add(doc)
            db.flush()
            article = Article(
                raw_document_id=doc.id,
                source_id=sources[tier].id,
                url=url,
                title=title,
                summary=f"{title} 摘要",
                summary_zh=f"{title} 中文摘要",
                key_points=[{"point": "要点", "evidence": content[:40]}],
                category="model",
                tags=[key],
                importance_score=score,
                novelty_score=70,
                credibility_score=95 if tier == 1 else 60,
                final_score=score,
                status="analyzed",
                analyzed_at=published_at or now,
            )
            db.add(article)
            db.flush()
            vector = _vector(content)
            db.add(
                ArticleChunk(
                    article_id=article.id,
                    chunk_index=0,
                    content=content,
                    token_count=len(content) // 4,
                    embedding=vector,
                    embedding_model="bge-m3",
                )
            )
            db.commit()
            return article

        main = add_article(1, f"模型发布 {key}", "模型发布：OpenAI 发布新模型，推理能力提升。", 82.0)
        same_event = add_article(2, f"模型发布 {key} 更新", "模型发布：OpenAI 发布新模型，推理能力提升。", 70.0)
        rumor = add_article(3, f"社区传闻 另一个话题 {key}", "社区传闻：某团队将开源新的智能体框架。", 55.0)
        high = add_article(1, f"开源框架发布 独立事件 {key}", "开源框架发布：LangGraph 推出新版本。", 90.0)

        entity = Entity(name=f"Corp {key}", canonical_name=f"Corp {key}", entity_type="company", mention_count=1)
        duplicate = Entity(name=f"corp {key}", canonical_name=f"corp {key}", entity_type="company", mention_count=1)
        db.add_all([entity, duplicate])
        db.flush()
        db.add_all(
            [
                ArticleEntity(article_id=main.id, entity_id=entity.id, role="subject"),
                ArticleEntity(article_id=high.id, entity_id=duplicate.id, role="subject"),
            ]
        )
        db.commit()
    yield SimpleNamespace(
        key=key,
        main_id=int(main.id),
        same_event_id=int(same_event.id),
        rumor_id=int(rumor.id),
        high_id=int(high.id),
        entity_id=int(entity.id),
        duplicate_entity_id=int(duplicate.id),
        github_url=f"https://github.com/example-{key}/repo",
        hn_url="https://news.ycombinator.com/item?id=4242",
        source_id=int(sources[1].id),
    )

    with SessionLocal() as db:
        topic_ids = [row for row in db.scalars(select(Topic.id).where(Topic.slug.like(f"%{key}%"))).all()]
        article_ids = [row for row in db.scalars(select(Article.id).where(Article.title.like(f"%{key}%"))).all()]
        knowledge_ids = [
            row for row in db.scalars(select(KnowledgeItem.id).where(KnowledgeItem.title.like(f"%{key}%"))).all()
        ]
        run_ids = [row for row in db.scalars(select(AgentRun.id).where(AgentRun.goal.like(f"%{key}%"))).all()]
        if knowledge_ids:
            db.execute(delete(KnowledgeCitation).where(KnowledgeCitation.knowledge_item_id.in_(knowledge_ids)))
            db.execute(delete(KnowledgeItem).where(KnowledgeItem.id.in_(knowledge_ids)))
        if topic_ids:
            db.execute(delete(TopicMetricDaily).where(TopicMetricDaily.topic_id.in_(topic_ids)))
            db.execute(delete(ArticleTopic).where(ArticleTopic.topic_id.in_(topic_ids)))
            db.execute(delete(TrendSignal).where(TrendSignal.topic_id.in_(topic_ids)))
            db.execute(delete(Topic).where(Topic.id.in_(topic_ids)))
        if article_ids:
            db.execute(delete(ExternalSignal).where(ExternalSignal.article_id.in_(article_ids)))
            db.execute(delete(ArticleEntity).where(ArticleEntity.article_id.in_(article_ids)))
            db.execute(delete(ArticleChunk).where(ArticleChunk.article_id.in_(article_ids)))
            db.execute(delete(Article).where(Article.id.in_(article_ids)))
        db.execute(delete(Event).where(Event.title.like(f"%{key}%")))
        db.execute(delete(Entity).where(Entity.canonical_name.like(f"%{key}%")))
        db.execute(delete(RawDocument).where(RawDocument.title.like(f"%{key}%")))
        db.execute(delete(Source).where(Source.name.like(f"%{key}%")))
        if run_ids:
            db.execute(delete(AgentRun).where(AgentRun.id.in_(run_ids)))
        db.commit()


def _ctx(db, run_id: int, params: dict | None = None) -> AgentContext:
    return AgentContext(
        agent_name="knowledge",
        goal="阶段 2 集成测试",
        run_id=run_id,
        token_budget=60_000,
        max_steps=30,
        params=params or {},
        db=db,
    )


def test_knowledge_ingest_events_topics_and_citations(phase2_env):
    settings = _settings()
    with SessionLocal() as db:
        run = create_run(db, goal=f"知识入库 {phase2_env.key}", trigger_type="schedule", settings=settings)
        ctx = _ctx(
            db,
            run.id,
            {
                "limit": 10,
                "article_ids": [
                    phase2_env.main_id,
                    phase2_env.same_event_id,
                    phase2_env.rumor_id,
                    phase2_env.high_id,
                ],
            },
        )
        agent = KnowledgeAgent(settings=settings, llm=FakeLLM([], available=False))
        result = agent.run(ctx, "ingest")

        assert result["articles"] == 4
        assert result["events_created"] >= 2
        assert result["events_merged"] >= 1
        assert result["topics_linked"] >= 1
        assert result["knowledge_created"] >= 1
        assert result["entities_merged"] >= 1

        main = db.get(Article, phase2_env.main_id)
        same = db.get(Article, phase2_env.same_event_id)
        rumor = db.get(Article, phase2_env.rumor_id)
        assert main.event_id is not None and main.event_id == same.event_id
        rumor_event = db.get(Event, rumor.event_id)
        assert rumor_event.verification_status == "unverified"

        merged = db.get(Entity, phase2_env.duplicate_entity_id)
        assert merged.merged_into == phase2_env.entity_id

        items = db.scalars(select(KnowledgeItem).where(KnowledgeItem.created_by_run == run.id)).all()
        assert items, "高分文章应沉淀知识条目"
        citations = db.scalars(
            select(KnowledgeCitation).where(KnowledgeCitation.knowledge_item_id.in_([item.id for item in items]))
        ).all()
        assert citations, "知识条目必须有引用"

        topics = db.scalars(select(Topic).where(Topic.slug.like(f"%{phase2_env.key}%"))).all()
        assert topics and all(topic.origin == "discovered" for topic in topics)


def test_trend_metrics_and_signals_from_knowledge_events(phase2_env):
    settings = _settings(trend_emerging_min_events=1)
    today = datetime.now(UTC).date()
    with SessionLocal() as db:
        knowledge_run = create_run(db, goal=f"知识入库 {phase2_env.key}", trigger_type="schedule", settings=settings)
        KnowledgeAgent(settings=settings, llm=FakeLLM([], available=False)).run(
            _ctx(
                db,
                knowledge_run.id,
                {
                    "limit": 10,
                    "article_ids": [
                        phase2_env.main_id,
                        phase2_env.same_event_id,
                        phase2_env.rumor_id,
                        phase2_env.high_id,
                    ],
                },
            ),
            "ingest",
        )

        run = create_run(db, goal=f"趋势指标 {phase2_env.key}", trigger_type="schedule", settings=settings)
        ctx = _ctx(db, run.id, {"period_end": today.isoformat(), "recompute_days": 7, "window_days": 7})
        agent = TrendAgent(settings=settings, llm=FakeLLM([], available=False))
        metrics = agent.run(ctx, "compute_metrics")
        assert metrics["topic_days"] >= 1

        topic_ids = [row for row in db.scalars(select(Topic.id).where(Topic.slug.like(f"%{phase2_env.key}%"))).all()]
        rows = db.scalars(select(TopicMetricDaily).where(TopicMetricDaily.topic_id.in_(topic_ids))).all()
        assert rows and any(float(row.heat_score) > 0 for row in rows)
        assert any(int(row.event_count) >= 1 for row in rows)

        detected = agent.run(_ctx(db, run.id, {"period_end": today.isoformat(), "window_days": 7}), "detect_signals")
        assert detected["signals"] >= 1
        signals = db.scalars(
            select(TrendSignal).where(TrendSignal.topic_id.in_(topic_ids), TrendSignal.period_end == today)
        ).all()
        assert signals and all(signal.evidence for signal in signals)
        assert all(signal.explanation for signal in signals)


def test_capture_external_signals_github_and_hn(phase2_env):
    settings = _settings()
    with SessionLocal() as db:
        article = db.get(Article, phase2_env.high_id)
        article.url = phase2_env.github_url
        hn_article = db.get(Article, phase2_env.main_id)
        hn_article.url = phase2_env.hn_url
        db.commit()

        def handler(request: httpx.Request) -> httpx.Response:
            if "api.github.com" in str(request.url):
                return httpx.Response(
                    200,
                    json={"stargazers_count": 1200, "forks_count": 45},
                )
            if "hacker-news.firebaseio.com" in str(request.url):
                return httpx.Response(200, json={"score": 320, "descendants": 88})
            return httpx.Response(404, json={})

        client = httpx.Client(transport=httpx.MockTransport(handler))
        result = capture_external_signals(db, settings, limit=10, client=client)
        client.close()

        assert result["github_captured"] >= 1
        assert result["hn_captured"] >= 1
        signals = db.scalars(
            select(ExternalSignal).where(ExternalSignal.article_id.in_([phase2_env.high_id, phase2_env.main_id]))
        ).all()
        types = {signal.signal_type for signal in signals}
        assert {"github_stars", "github_forks", "hn_points", "hn_comments"} <= types

        # 24 小时内重复采集应跳过
        client = httpx.Client(transport=httpx.MockTransport(handler))
        second = capture_external_signals(db, settings, limit=10, client=client)
        client.close()
        assert second["skipped_recent"] >= 1


def test_capture_external_signals_huggingface_and_reddit(phase2_env):
    settings = _settings()
    with SessionLocal() as db:
        hf_article = db.get(Article, phase2_env.high_id)
        hf_article.url = "https://huggingface.co/example-org/agent-model"
        reddit_article = db.get(Article, phase2_env.main_id)
        reddit_article.url = "https://www.reddit.com/r/LocalLLaMA/comments/abc123/agent_model/"
        db.commit()

        def handler(request: httpx.Request) -> httpx.Response:
            if "huggingface.co/api/models/" in str(request.url):
                return httpx.Response(200, json={"likes": 234, "downloads": 5678})
            if "reddit.com/r/LocalLLaMA/comments/abc123.json" in str(request.url):
                return httpx.Response(
                    200,
                    json=[{"data": {"children": [{"data": {"score": 456, "num_comments": 78}}]}}],
                )
            return httpx.Response(404, json={})

        client = httpx.Client(transport=httpx.MockTransport(handler))
        result = capture_external_signals(db, settings, limit=10, client=client)
        client.close()

        assert result["hf_captured"] >= 1
        assert result["reddit_captured"] >= 1
        signals = db.scalars(
            select(ExternalSignal).where(
                ExternalSignal.article_id.in_([phase2_env.high_id, phase2_env.main_id])
            )
        ).all()
        by_type = {signal.signal_type: int(signal.value) for signal in signals}
        assert by_type.get("hf_likes") == 234 and by_type.get("hf_downloads") == 5678
        assert by_type.get("reddit_score") == 456 and by_type.get("reddit_comments") == 78

        client = httpx.Client(transport=httpx.MockTransport(handler))
        second = capture_external_signals(db, settings, limit=10, client=client)
        client.close()
        assert second["skipped_recent"] >= 2
