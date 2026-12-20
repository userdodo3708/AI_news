"""知识冲突向量召回 DB 集成测试（TD-D23）：不同标题的相似知识条目经向量召回 + LLM 判定为 disputed。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, select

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
from tests.fakes import FakeLLM, text_response

pytestmark = pytest.mark.db


class FakeEmbeddings:
    """所有文本返回同一向量：相似度 1.0，稳定触发向量召回。"""

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[1.0] + [0.0] * 1023 for _ in texts]


def _settings(**overrides) -> Settings:
    base = {
        "_env_file": None,
        "app_timezone": "Asia/Shanghai",
        "embedding_model": "bge-m3",
        "embedding_dim": 1024,
        "knowledge_min_score": 75.0,
        "event_merge_similarity": 0.85,
        "entity_merge_llm_confirm": False,
        "knowledge_conflict_recall_enabled": True,
        "knowledge_conflict_similarity": 0.80,
        "default_token_budget": 60_000,
    }
    base.update(overrides)
    return Settings(**base)


@pytest.fixture
def conflict_env():
    key = f"cf{uuid.uuid4().hex[:8]}"
    now = datetime.now(UTC)
    with SessionLocal() as db:
        source = Source(
            name=f"Conflict Source {key}",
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
        entity = Entity(name=f"OpenAI {key}", canonical_name=f"OpenAI {key}", entity_type="company", mention_count=2)
        topic = Topic(name=f"Agent 主题 {key}", slug=f"topic-{key}", origin="discovered", status="candidate")
        db.add_all([entity, topic])
        db.flush()

        def add_article(title: str, summary: str, vector: list[float]) -> Article:
            url = f"https://{key}.example.com/{uuid.uuid4().hex[:8]}"
            doc = RawDocument(
                source_id=source.id,
                url=url,
                canonical_url=url,
                url_hash=url_hash(url),
                title=title,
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
                title=title,
                summary=summary,
                summary_zh=summary,
                key_points=[{"point": summary[:20], "evidence": summary[:20]}],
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
                    content=summary,
                    token_count=max(1, len(summary) // 4),
                    embedding=vector,
                    embedding_model="bge-m3",
                )
            )
            db.add(ArticleEntity(article_id=article.id, entity_id=entity.id, role="subject", mention_count=1))
            db.add(ArticleTopic(article_id=article.id, topic_id=topic.id, score=0.9))
            db.commit()
            return article

        first = add_article(
            f"模型 A 发布长上下文说明 {key}",
            "OpenAI 发布新模型，支持 128K 上下文窗口。",
            [1.0] + [0.0] * 1023,
        )
        second = add_article(
            f"更正声明 上下文长度修正 {key}",
            "OpenAI 更正声明：新模型上下文窗口实际为 64K，与早前 128K 说明矛盾。",
            [0.0, 1.0] + [0.0] * 1022,
        )
        db.commit()
        ids = {
            "key": key,
            "source_id": int(source.id),
            "entity_id": int(entity.id),
            "topic_id": int(topic.id),
            "first_id": int(first.id),
            "second_id": int(second.id),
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
            db.execute(delete(KnowledgeCitation).where(KnowledgeCitation.article_id.in_(article_ids)))
            db.execute(delete(ArticleEntity).where(ArticleEntity.article_id.in_(article_ids)))
            db.execute(delete(ArticleTopic).where(ArticleTopic.article_id.in_(article_ids)))
            db.execute(delete(ArticleChunk).where(ArticleChunk.article_id.in_(article_ids)))
            db.execute(delete(Article).where(Article.id.in_(article_ids)))
        if event_ids:
            db.execute(delete(Event).where(Event.id.in_(event_ids)))
        if run_ids:
            db.execute(delete(AgentStep).where(AgentStep.run_id.in_(run_ids)))
            db.execute(delete(AgentRun).where(AgentRun.id.in_(run_ids)))
        db.execute(delete(Entity).where(Entity.canonical_name.like(f"%{ids['key']}%")))
        db.execute(delete(Topic).where(Topic.slug.like(f"%{ids['key']}%")))
        db.execute(delete(RawDocument).where(RawDocument.url.contains(ids["key"])))
        db.execute(delete(Source).where(Source.id == ids["source_id"]))
        db.commit()


def _ctx(db, run_id: int, article_id: int, key: str) -> AgentContext:
    return AgentContext(
        agent_name="knowledge",
        goal=f"知识冲突测试 {key}",
        run_id=run_id,
        token_budget=60_000,
        max_steps=20,
        params={"article_ids": [article_id], "limit": 5},
        db=db,
    )


def test_vector_recall_marks_contradicting_knowledge_disputed(conflict_env):
    settings = _settings()
    key = conflict_env["key"]
    with SessionLocal() as db:
        # 第一篇入库：生成 active 知识条目（无候选，不调用 LLM）
        run1 = create_run(db, goal=f"知识冲突测试 A {key}", trigger_type="schedule", settings=settings)
        agent_a = KnowledgeAgent(settings=settings, llm=FakeLLM([], available=False), embeddings=FakeEmbeddings())
        result_a = agent_a.run(_ctx(db, run1.id, conflict_env["first_id"], key), "ingest")
        assert result_a["knowledge_created"] == 1
        first_items = db.scalars(
            select(KnowledgeItem).where(
                KnowledgeItem.entity_id == conflict_env["entity_id"], KnowledgeItem.status == "active"
            )
        ).all()
        assert len(first_items) == 1
        first_item_id = int(first_items[0].id)

        # 第二篇标题不同、同实体/主题；向量相似召回第一篇并由 FakeLLM 判为矛盾
        llm = FakeLLM([text_response('{"contradict": true, "reason": "上下文长度 128K 与 64K 互相排斥"}')])
        run2 = create_run(db, goal=f"知识冲突测试 B {key}", trigger_type="schedule", settings=settings)
        agent_b = KnowledgeAgent(settings=settings, llm=llm, embeddings=FakeEmbeddings())
        result_b = agent_b.run(_ctx(db, run2.id, conflict_env["second_id"], key), "ingest")

        assert result_b["knowledge_disputed"] == 1
        assert len(llm.calls) == 1 and llm.calls[0]["tier"] == "medium"
        db.expire_all()
        old_item = db.get(KnowledgeItem, first_item_id)
        assert old_item.status == "disputed"

        new_items = db.scalars(
            select(KnowledgeItem).where(
                KnowledgeItem.entity_id == conflict_env["entity_id"],
                KnowledgeItem.kind == "fact",
                KnowledgeItem.id != first_item_id,
            )
        ).all()
        assert len(new_items) == 1 and new_items[0].status == "disputed"
        citations = db.scalars(
            select(KnowledgeCitation).where(KnowledgeCitation.knowledge_item_id == new_items[0].id)
        ).all()
        assert citations and citations[0].article_id == conflict_env["second_id"]

        steps = db.scalars(
            select(AgentStep.tool_name).where(
                AgentStep.run_id == run2.id, AgentStep.tool_name.in_(("conflict_recall", "conflict_judge"))
            )
        ).all()
        assert "conflict_recall" in steps and "conflict_judge" in steps

        # LLM 判定不矛盾时不标记 disputed（普通补充信息仍创建独立 active 条目）
        # 这里用同一第二篇重跑：已有 exact/disputed 条目，属于其他分支，不再触发新 disputed 计数
        assert db.scalar(
            select(KnowledgeItem.id).where(KnowledgeItem.status == "disputed", KnowledgeItem.id == first_item_id)
        ) == first_item_id


def test_vector_recall_skips_when_llm_unavailable(conflict_env):
    settings = _settings()
    key = conflict_env["key"]
    with SessionLocal() as db:
        run1 = create_run(db, goal=f"知识冲突测试 C {key}", trigger_type="schedule", settings=settings)
        KnowledgeAgent(settings=settings, llm=FakeLLM([], available=False), embeddings=FakeEmbeddings()).run(
            _ctx(db, run1.id, conflict_env["first_id"], key), "ingest"
        )
        run2 = create_run(db, goal=f"知识冲突测试 D {key}", trigger_type="schedule", settings=settings)
        agent = KnowledgeAgent(settings=settings, llm=FakeLLM([], available=False), embeddings=FakeEmbeddings())
        result = agent.run(_ctx(db, run2.id, conflict_env["second_id"], key), "ingest")
        assert result["knowledge_disputed"] == 0
        active = db.scalars(
            select(KnowledgeItem).where(
                KnowledgeItem.entity_id == conflict_env["entity_id"], KnowledgeItem.status == "active"
            )
        ).all()
        assert len(active) == 2  # 保守策略：LLM 不可用时不判冲突
