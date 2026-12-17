"""P1 质量基线集成测试（真实 PostgreSQL）：
L4 多 chunk 判重（TD-D01）、实体向量合并（TD-D03）、候选话题发现（TD-D21）。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, select

from app.agents.analyst import AnalystAgent
from app.agents.knowledge import KnowledgeAgent
from app.core.config import Settings
from app.db.models import (
    AgentRun,
    Article,
    ArticleChunk,
    ArticleEntity,
    ArticleTopic,
    Entity,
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


def _settings(**overrides) -> Settings:
    base = {
        "_env_file": None,
        "embedding_provider": "tei",
        "embedding_model": "quality-fixture-model",
        "embedding_dim": 1024,
        "embedding_base_url": "http://127.0.0.1:9",
        "l4_duplicate_threshold": 0.95,
        "entity_merge_similarity": 0.9,
        "entity_merge_auto_similarity": 0.99,
        "entity_merge_llm_confirm": True,
        "topic_cluster_backend": "tfidf",
        "topic_cluster_min_size": 2,
        "topic_cluster_similarity": 0.2,
        "topic_cluster_window_days": 14,
        "trend_emerging_min_events": 2,
        "trend_window_days": 7,
    }
    base.update(overrides)
    return Settings(**base)


def _basis(index: int, dim: int = 1024) -> list[float]:
    vector = [0.0] * dim
    vector[index % dim] = 1.0
    return vector


def _ctx(db, run_id: int, params: dict | None = None) -> AgentContext:
    return AgentContext(
        agent_name="knowledge",
        goal="P1 质量基线集成测试",
        run_id=run_id,
        token_budget=60_000,
        max_steps=30,
        params=params or {},
        db=db,
    )


class SameVectorEmbeddings:
    """所有文本返回同一单位向量（用于触发实体向量候选合并）。"""

    def __init__(self, vectors: dict[str, list[float]] | None = None) -> None:
        self.vectors = vectors or {}

    def embed_texts(self, texts: list[str], *, batch_size: int = 8) -> list[list[float]]:
        return [self.vectors.get(text, _basis(0)) for text in texts]


def _add_article(db, *, source: Source, key: str, title: str, summary: str, tags: list[str], published_at: datetime) -> Article:
    url = f"https://{key}.example.com/{uuid.uuid4().hex[:8]}"
    document = RawDocument(
        source_id=source.id,
        url=url,
        canonical_url=url,
        url_hash=url_hash(url),
        title=title,
        published_at=published_at,
        fetched_at=published_at,
        http_status=200,
        raw_meta={},
    )
    db.add(document)
    db.flush()
    article = Article(
        raw_document_id=document.id,
        source_id=source.id,
        url=url,
        title=title,
        summary=summary,
        summary_zh=summary,
        category="model",
        tags=tags,
        importance_score=80,
        novelty_score=70,
        credibility_score=90,
        final_score=80,
        status="analyzed",
        analyzed_at=published_at,
        published_at=published_at,
    )
    db.add(article)
    db.flush()
    return article


def _cleanup(db, key: str, *, article_ids: list[int] | None = None, source_ids: list[int] | None = None,
             entity_ids: list[int] | None = None, run_ids: list[int] | None = None) -> None:
    if entity_ids:
        db.execute(delete(ArticleEntity).where(ArticleEntity.entity_id.in_(entity_ids)))
        db.execute(delete(Entity).where(Entity.id.in_(entity_ids)))
    if article_ids:
        topic_ids = [row for row in db.scalars(select(ArticleTopic.topic_id).where(ArticleTopic.article_id.in_(article_ids))).all()]
        if topic_ids:
            db.execute(delete(ArticleTopic).where(ArticleTopic.topic_id.in_(topic_ids)))
            db.execute(delete(Topic).where(Topic.id.in_(topic_ids)))
        db.execute(delete(ArticleChunk).where(ArticleChunk.article_id.in_(article_ids)))
        db.execute(delete(Article).where(Article.id.in_(article_ids)))
    db.execute(delete(RawDocument).where(RawDocument.url.like(f"%{key}%")))
    if source_ids:
        db.execute(delete(Source).where(Source.id.in_(source_ids)))
    if run_ids:
        db.execute(delete(AgentRun).where(AgentRun.id.in_(run_ids)))
    db.commit()


def test_l4_multi_chunk_detects_duplicate_beyond_first_chunk():
    key = f"l4{uuid.uuid4().hex[:8]}"
    now = datetime.now(UTC)
    settings = _settings()
    with SessionLocal() as db:
        source = Source(
            name=f"L4 Source {key}",
            source_type="official_blog",
            homepage_url=f"https://{key}.example.com",
            fetch_method="rss",
            language="en",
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
        existing = _add_article(
            db, source=source, key=key, title=f"Existing {key}", summary="existing", tags=[key], published_at=now
        )
        db.add(
            ArticleChunk(
                article_id=existing.id, chunk_index=0, content="first chunk", token_count=10,
                embedding=_basis(1), embedding_model=settings.embedding_model,
            )
        )
        db.add(
            ArticleChunk(
                article_id=existing.id, chunk_index=1, content="second chunk", token_count=10,
                embedding=_basis(2), embedding_model=settings.embedding_model,
            )
        )
        db.commit()
        run = create_run(db, goal=f"L4 多 chunk 判重 {key}", trigger_type="schedule", settings=settings)
        agent = AnalystAgent(settings=settings, llm=FakeLLM([], available=False), embeddings=SameVectorEmbeddings())
        # 新文章首 chunk 与已有首 chunk 不同（不相似），但第二 chunk 与已有第二 chunk 完全一致
        duplicate_of, audit = agent._find_vector_duplicate(db, [_basis(7), _basis(2)])
        assert duplicate_of == existing.id
        assert audit["matched"] is True
        assert audit["best_chunk_index"] == 1
        assert audit["chunks_compared"] == 2 and audit["best_similarity"] == pytest.approx(1.0)
        _cleanup(db, key, article_ids=[int(existing.id)], source_ids=[int(source.id)], run_ids=[int(run.id)])


def test_entity_vector_merge_with_llm_confirmation_and_audit():
    key = f"em{uuid.uuid4().hex[:8]}"
    settings = _settings()
    with SessionLocal() as db:
        run = create_run(db, goal=f"实体向量合并 {key}", trigger_type="schedule", settings=settings)
        left = Entity(
            name=f"Open AI Labs {key}", canonical_name=f"OpenAI Labs {key}", entity_type="company",
            aliases=[], external_ids={}, mention_count=5,
        )
        right = Entity(
            name=f"OpenAI-Labs {key}", canonical_name=f"OpenAI Labs Inc {key}", entity_type="company",
            aliases=[], external_ids={}, mention_count=1,
        )
        db.add_all([left, right])
        db.commit()
        db.refresh(left)
        db.refresh(right)
        agent = KnowledgeAgent(
            settings=settings,
            llm=FakeLLM([text_response('{"same_entity": true, "reason": "fixture 判定为同一实体"}')], available=True),
            embeddings=SameVectorEmbeddings(),
        )
        ctx = _ctx(db, run.id)
        merged = agent._merge_entities(db, {int(left.id), int(right.id)}, ctx=ctx)
        db.commit()
        assert merged == 1
        survivor = db.get(Entity, int(left.id))
        absorbed = db.get(Entity, int(right.id))
        assert survivor is not None and absorbed is not None
        assert absorbed.merged_into == survivor.id
        merges = (survivor.external_ids or {}).get("merges") or []
        assert merges and merges[-1]["method"] == "vector"
        assert merges[-1]["entity_id"] == int(right.id)
        assert merges[-1]["similarity"] == pytest.approx(1.0)
        _cleanup(db, key, entity_ids=[int(left.id), int(right.id)], run_ids=[int(run.id)])


def test_discover_topics_writes_candidate_topics_and_article_links():
    key = f"tp{uuid.uuid4().hex[:8]}"
    now = datetime.now(UTC)
    settings = _settings()
    with SessionLocal() as db:
        source = Source(
            name=f"Topic Source {key}",
            source_type="media",
            homepage_url=f"https://{key}.example.com",
            fetch_method="rss",
            language="zh",
            credibility_tier=2,
            source_weight=0.7,
            fetch_interval_minutes=60,
            store_full_text=False,
            enabled=True,
            config={"seed_key": key},
        )
        db.add(source)
        db.commit()
        db.refresh(source)
        articles = []
        texts = [
            ("智能体框架发布：多智能体协作与工具调用", ["智能体", "框架", "工具调用"]),
            ("多智能体协作框架新增工具调用能力", ["智能体", "框架", "工具调用"]),
            ("智能体工具调用框架性能评测", ["智能体", "框架", "工具调用"]),
            ("大模型推理加速：量化部署实践", ["推理加速", "量化", "部署"]),
            ("量化推理加速让大模型部署更便宜", ["推理加速", "量化", "部署"]),
            ("大模型量化部署性能对比", ["推理加速", "量化", "部署"]),
        ]
        for title, tags in texts:
            articles.append(
                _add_article(db, source=source, key=key, title=title, summary=title, tags=[*tags, key], published_at=now)
            )
        db.commit()
        run = create_run(db, goal=f"话题聚类 {key}", trigger_type="schedule", settings=settings)
        agent = KnowledgeAgent(settings=settings, llm=FakeLLM([], available=False))
        result = agent.run(_ctx(db, run.id, {"window_days": 14, "min_size": 2, "threshold": 0.2}), "discover_topics")
        assert result["articles"] >= 6
        assert result["clusters"] >= 2, result
        assert result["backend"] == "tfidf"
        assert result["article_topics"] >= 4
        ids = [int(article.id) for article in articles]
        topic_ids = [row for row in db.scalars(select(ArticleTopic.topic_id).where(ArticleTopic.article_id.in_(ids))).all()]
        assert topic_ids
        topics = db.scalars(select(Topic).where(Topic.id.in_(topic_ids))).all()
        assert topics and all(topic.origin == "discovered" and topic.status == "candidate" for topic in topics)
        assert all(topic.keywords for topic in topics)
        _cleanup(db, key, article_ids=ids, source_ids=[int(source.id)], run_ids=[int(run.id)])
