"""定向知识复核 DB 集成测试（TD-D24）：目标文档入库 + 范围内过期检查 + 审计。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, func, select

from app.agents.knowledge import KnowledgeAgent
from app.core.config import Settings
from app.db.models import (
    AgentRun,
    AgentStep,
    Article,
    ArticleChunk,
    ArticleEntity,
    ArticleTopic,
    Entity,
    Event,
    KnowledgeCitation,
    KnowledgeItem,
    RawDocument,
    Source,
    Topic,
)
from app.db.session import SessionLocal
from app.pipeline.url import url_hash
from app.runtime.context import AgentContext
from app.services.runs import create_run
from tests.fakes import FakeLLM

pytestmark = pytest.mark.db


class FakeEmbeddings:
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[0.01] * 1024 for _ in texts]


def _settings(**overrides) -> Settings:
    base = {
        "_env_file": None,
        "app_timezone": "Asia/Shanghai",
        "embedding_model": "bge-m3",
        "embedding_dim": 1024,
        "knowledge_min_score": 75.0,
        "event_merge_similarity": 0.85,
        "entity_merge_llm_confirm": False,
        "default_token_budget": 60_000,
    }
    base.update(overrides)
    return Settings(**base)


@pytest.fixture
def reconcile_env():
    key = f"rec{uuid.uuid4().hex[:8]}"
    now = datetime.now(UTC)
    with SessionLocal() as db:
        source = Source(
            name=f"Reconcile Source {key}",
            source_type="official_blog",
            homepage_url=f"https://{key}.example.com",
            fetch_method="rss",
            language="zh",
            credibility_tier=1,
            source_weight=1.0,
            fetch_interval_minutes=60,
            store_full_text=False,
            enabled=True,
            config={"seed_key": key},
        )
        db.add(source)
        db.commit()
        db.refresh(source)

        url = f"https://{key}.example.com/article"
        doc = RawDocument(
            source_id=source.id,
            url=url,
            canonical_url=url,
            url_hash=url_hash(url),
            title=f"订阅命中文档 {key}",
            published_at=now,
            fetched_at=now,
            http_status=200,
            raw_meta={},
        )
        db.add(doc)
        db.flush()
        article = Article(
            raw_document_id=doc.id,
            source_id=source.id,
            url=url,
            title=f"订阅命中文档 {key}",
            summary="OpenAI 发布新一代智能体模型",
            summary_zh="OpenAI 发布新一代智能体模型，支持长程任务。",
            key_points=[{"point": "支持长程任务", "evidence": "支持长程任务"}],
            category="model",
            tags=[key],
            importance_score=82.0,
            novelty_score=80.0,
            credibility_score=95.0,
            final_score=82.0,
            status="analyzed",
            analyzed_at=now,
        )
        db.add(article)
        db.flush()
        db.add(
            ArticleChunk(
                article_id=article.id,
                chunk_index=0,
                content="OpenAI 发布新一代智能体模型，支持长程任务。",
                token_count=12,
                embedding=[0.01] * 1024,
                embedding_model="bge-m3",
            )
        )
        entity = Entity(name=f"OpenAI {key}", canonical_name=f"OpenAI {key}", entity_type="company", mention_count=1)
        topic = Topic(name=f"Agent 主题 {key}", slug=f"topic-{key}", origin="discovered", status="candidate")
        db.add_all([entity, topic])
        db.flush()
        db.add(ArticleEntity(article_id=article.id, entity_id=entity.id, role="subject", mention_count=1))
        db.add(ArticleTopic(article_id=article.id, topic_id=topic.id, score=0.9))
        expired_target = KnowledgeItem(
            kind="fact",
            title=f"目标范围内过期知识 {key}",
            content="旧结论",
            entity_id=entity.id,
            topic_id=topic.id,
            status="active",
            valid_to=now - timedelta(days=1),
        )
        expired_control = KnowledgeItem(
            kind="fact",
            title=f"范围外过期知识 {key}",
            content="范围外旧结论",
            entity_id=None,
            topic_id=None,
            status="active",
            valid_to=now - timedelta(days=1),
        )
        db.add_all([expired_target, expired_control])
        db.commit()
        ids = {
            "key": key,
            "source_id": int(source.id),
            "article_id": int(article.id),
            "entity_id": int(entity.id),
            "topic_id": int(topic.id),
            "expired_target_id": int(expired_target.id),
            "expired_control_id": int(expired_control.id),
        }
    yield ids
    with SessionLocal() as db:
        knowledge_ids = list(
            db.scalars(select(KnowledgeItem.id).where(KnowledgeItem.title.like(f"%{ids['key']}%"))).all()
        )
        article_ids = list(db.scalars(select(Article.id).where(Article.title.like(f"%{ids['key']}%"))).all())
        run_ids = list(db.scalars(select(AgentRun.id).where(AgentRun.goal.like(f"%{ids['key']}%"))).all())
        event_ids = list(db.scalars(select(Event.id).where(Event.title.like(f"%{ids['key']}%"))).all())
        if knowledge_ids:
            db.execute(delete(KnowledgeCitation).where(KnowledgeCitation.knowledge_item_id.in_(knowledge_ids)))
            db.execute(delete(KnowledgeItem).where(KnowledgeItem.id.in_(knowledge_ids)))
        if article_ids:
            db.execute(
                delete(KnowledgeCitation).where(KnowledgeCitation.article_id.in_(article_ids))
            )
            db.execute(delete(ArticleEntity).where(ArticleEntity.article_id.in_(article_ids)))
            db.execute(delete(ArticleTopic).where(ArticleTopic.article_id.in_(article_ids)))
            db.execute(delete(ArticleChunk).where(ArticleChunk.article_id.in_(article_ids)))
            db.execute(delete(Article).where(Article.id.in_(article_ids)))
        if event_ids:
            db.execute(delete(Event).where(Event.id.in_(event_ids)))
        db.execute(delete(AgentStep).where(AgentStep.run_id.in_(run_ids)) if run_ids else delete(AgentStep).where(AgentStep.id == -1))
        if run_ids:
            db.execute(delete(AgentRun).where(AgentRun.id.in_(run_ids)))
        db.execute(delete(Entity).where(Entity.canonical_name.like(f"%{ids['key']}%")))
        db.execute(delete(Topic).where(Topic.slug.like(f"%{ids['key']}%")))
        db.execute(delete(RawDocument).where(RawDocument.url.contains(ids["key"])))
        db.execute(delete(Source).where(Source.id == ids["source_id"]))
        db.commit()


def test_targeted_reconcile_ingests_targets_and_scopes_expiry(reconcile_env):
    settings = _settings()
    agent = KnowledgeAgent(settings=settings, llm=FakeLLM([], available=False), embeddings=FakeEmbeddings())
    with SessionLocal() as db:
        run = create_run(db, goal=f"定向复核 {reconcile_env['key']}", trigger_type="subscription", settings=settings)
        ctx = AgentContext(
            agent_name="knowledge",
            goal=f"定向复核 {reconcile_env['key']}",
            run_id=int(run.id),
            token_budget=60_000,
            max_steps=20,
            params={
                "article_ids": [reconcile_env["article_id"]],
                "entity_ids": [reconcile_env["entity_id"]],
                "topic_ids": [reconcile_env["topic_id"]],
                "targeted": True,
            },
            db=db,
        )
        result = agent.run(ctx, action="reconcile")
        assert result["mode"] == "targeted"
        assert result["articles"] == 1
        assert result["expired_knowledge"] == 1

        db.expire_all()
        article = db.get(Article, reconcile_env["article_id"])
        assert article.event_id is not None
        event = db.get(Event, int(article.event_id))
        assert event is not None and event.title.startswith("订阅命中文档")

        expired_target = db.get(KnowledgeItem, reconcile_env["expired_target_id"])
        expired_control = db.get(KnowledgeItem, reconcile_env["expired_control_id"])
        assert expired_target.status == "outdated"
        assert expired_control.status == "active"  # 范围外过期条目不受影响

        created = db.scalars(
            select(KnowledgeItem).where(
                KnowledgeItem.entity_id == reconcile_env["entity_id"],
                KnowledgeItem.title.like(f"%{reconcile_env['key']}%"),
                KnowledgeItem.status == "active",
            )
        ).all()
        assert len(created) == 1
        assert created[0].kind == "fact" and created[0].content
        citation_count = db.scalar(
            select(func.count())
            .select_from(KnowledgeCitation)
            .where(
                KnowledgeCitation.knowledge_item_id == created[0].id,
                KnowledgeCitation.article_id == reconcile_env["article_id"],
            )
        )
        assert citation_count and citation_count >= 1

        steps = db.scalars(
            select(AgentStep).where(AgentStep.run_id == run.id, AgentStep.tool_name == "reconcile_targets")
        ).all()
        assert len(steps) == 1
        assert steps[0].agent_name == "knowledge"

        # 幂等重跑：不重复创建知识条目
        run2 = create_run(db, goal=f"定向复核重跑 {reconcile_env['key']}", trigger_type="subscription", settings=settings)
        ctx2 = AgentContext(
            agent_name="knowledge",
            goal=f"定向复核重跑 {reconcile_env['key']}",
            run_id=int(run2.id),
            token_budget=60_000,
            max_steps=20,
            params={"article_ids": [reconcile_env["article_id"]], "targeted": True},
            db=db,
        )
        result2 = agent.run(ctx2, action="reconcile")
        assert result2["mode"] == "targeted"
        assert result2["ingest"]["knowledge_created"] == 0
        count = db.scalar(
            select(func.count())
            .select_from(KnowledgeItem)
            .where(
                KnowledgeItem.entity_id == reconcile_env["entity_id"],
                KnowledgeItem.title.like(f"%{reconcile_env['key']}%"),
                KnowledgeItem.status == "active",
            )
        )
        assert count == 1
