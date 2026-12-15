"""集成测试（真实 PostgreSQL + FakeLLM + FakeEmbeddings，无外网）：
Analyst Agent 全流水线：粗筛 → 分类/摘要/要点/评分 → 证据校验 → 分块 → 向量化（Vector 读写/tSV）→ L4 去重 → 实体关系 → 落库。
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, select, text

from app.agents.analyst import AnalystAgent
from app.core.config import Settings
from app.db.models import (
    AgentRun,
    AgentStep,
    Article,
    ArticleChunk,
    ArticleEntity,
    Entity,
    EntityRelation,
    RawDocument,
    Source,
)
from app.db.session import SessionLocal
from app.pipeline.url import url_hash
from app.runtime.context import AgentContext
from app.services.runs import create_run
from tests.fakes import FakeLLM, text_response

pytestmark = pytest.mark.db


def _fake_vector(text: str) -> list[float]:
    rnd = random.Random(hashlib.sha256(text.encode("utf-8")).hexdigest())
    vec = [rnd.gauss(0.0, 1.0) for _ in range(1024)]
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


class FakeEmbeddings:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed_texts(self, texts: list[str], *, batch_size: int = 8) -> list[list[float]]:
        self.calls.append(list(texts))
        return [_fake_vector(t) for t in texts]


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        analyst_batch_limit=10,
        default_request_interval_seconds=0.0,
        alert_webhook_url=None,
        embedding_model="bge-m3",
        embedding_dim=1024,
    )


@pytest.fixture
def analyst_env():
    key = f"anlz{uuid.uuid4().hex[:8]}"
    with SessionLocal() as db:
        source = Source(
            name=f"Test Analyst Src {key}",
            source_type="media",
            homepage_url=f"https://{key}.test.example.com/feed.xml",
            feed_url=None,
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
        source_id = source.id

    def add_doc(title: str, *, raw_meta: dict | None = None) -> int:
        suffix = uuid.uuid4().hex[:8]
        url = f"https://{key}.test.example.com/{suffix}"
        with SessionLocal() as db:
            doc = RawDocument(
                source_id=source_id,
                url=url,
                canonical_url=url,
                url_hash=url_hash(url),
                title=title,
                published_at=datetime(2026, 12, 13, 8, 0, tzinfo=UTC),
                fetched_at=datetime.now(UTC),
                http_status=200,
                snapshot_path=None,
                raw_meta=raw_meta or {"summary": "摘要占位"},
            )
            db.add(doc)
            db.commit()
            db.refresh(doc)
            return doc.id

    yield SimpleNamespace(key=key, source_id=source_id, add_doc=add_doc)

    with SessionLocal() as db:
        doc_ids = [r[0] for r in db.execute(select(RawDocument.id).where(RawDocument.source_id == source_id)).all()]
        article_ids = [
            r[0] for r in db.execute(select(Article.id).where(Article.raw_document_id.in_(doc_ids))).all()
        ] if doc_ids else []
        if article_ids:
            db.execute(delete(Article).where(Article.id.in_(article_ids)))
        db.execute(delete(RawDocument).where(RawDocument.source_id == source_id))
        db.execute(delete(Entity).where(Entity.canonical_name.like(f"%{key}%")))
        db.execute(delete(Source).where(Source.id == source_id))
        from app.db.models import AgentRun

        db.execute(delete(AgentRun).where(AgentRun.goal.like(f"%{key}%")))
        db.commit()


def _screen(ok: bool, quality: int) -> str:
    return json.dumps({"is_ai_relevant": ok, "quality_hint": quality, "reason": "test"}, ensure_ascii=False)


def _analysis(key: str, *, importance: float, novelty: float, valid_points: list[dict], with_invalid: bool = False) -> str:
    points = list(valid_points)
    if with_invalid:
        points.append({"point": "编造的要点", "evidence": "官方宣布该模型将在下月全面开源并免费提供"})
    payload = {
        "summary": f"OpenAI-{key} 发布新模型 GPT-{key}，推理基准提升 12%。",
        "summary_zh": f"OpenAI-{key} 发布新模型 GPT-{key}，推理基准提升 12%。",
        "key_points": points,
        "category": "model",
        "tags": ["LLM", "Release"],
        "importance_score": importance,
        "importance_reason": "重要模型发布",
        "novelty_score": novelty,
        "novelty_reason": "新模型",
    }
    return json.dumps(payload, ensure_ascii=False)


def test_analyst_pipeline_end_to_end_db(analyst_env):
    key = analyst_env.key
    settings = _settings()
    content_ok = (
        f"OpenAI-{key} 于本周发布了新模型 GPT-{key}，主打智能体工具调用能力。\n"
        f"官方博客称，该模型在推理基准上得分提升了 12%，并支持更长的上下文窗口。\n"
        "开发者可以通过 API 立即试用，价格将在下周公布。"
    )
    content_low = f"研究团队 {key} 发布了一篇综述，回顾了近几年该方向的方法演进与常见问题。"
    content_irrelevant = "本周末城市举办马拉松比赛，部分道路将实施交通管制，请市民提前规划出行路线。"

    doc_ok = analyst_env.add_doc("OpenAI 发布新模型")
    doc_dup = analyst_env.add_doc("OpenAI 发布新模型（转载）")
    doc_irrelevant = analyst_env.add_doc("周末马拉松交通管制")
    doc_low = analyst_env.add_doc("某方向综述")
    doc_dupflag = analyst_env.add_doc("采集阶段已判定重复", raw_meta={"dedup": {"level": "simhash", "duplicate_of": 1}})
    contents = {
        doc_ok: content_ok,
        doc_dup: content_ok,  # 与 doc_ok 完全相同的正文 → L4 向量重复
        doc_irrelevant: content_irrelevant,
        doc_low: content_low,
        doc_dupflag: content_ok,
    }

    ok_points = [
        {"point": "发布新模型", "evidence": f"OpenAI-{key} 于本周发布了新模型 GPT-{key}，主打智能体工具调用能力。"},
        {"point": "基准提升", "evidence": "官方博客称，该模型在推理基准上得分提升了 12%，并支持更长的上下文窗口。"},
    ]
    dup_points = [{"point": "发布新模型", "evidence": f"OpenAI-{key} 于本周发布了新模型 GPT-{key}，主打智能体工具调用能力。"}]
    low_points = [{"point": "综述", "evidence": f"研究团队 {key} 发布了一篇综述，回顾了近几年该方向的方法演进与常见问题。"}]
    extraction = {
        "entities": [
            {
                "name": f"OpenAI-{key}", "canonical_name": f"OpenAI-{key}", "type": "company",
                "role": "subject", "mention_count": 2, "confidence": 0.95,
            },
            {
                "name": f"GPT-{key}", "canonical_name": f"GPT-{key}", "type": "model",
                "role": "subject", "mention_count": 3, "confidence": 0.9,
            },
        ],
        "relations": [
            {"subject": f"OpenAI-{key}", "predicate": "released", "object": f"GPT-{key}", "confidence": 0.9},
            {"subject": f"Unknown-{key}", "predicate": "uses", "object": f"GPT-{key}", "confidence": 0.5},
        ],
    }
    # 处理顺序按 raw_document id：doc_ok → doc_dup → doc_irrelevant → doc_low（doc_dupflag 在 LLM 前被跳过）
    llm = FakeLLM(
        [
            text_response(_screen(True, 88)),  # doc_ok screen
            # doc_ok analyze
            text_response(
                _analysis(key, importance=82, novelty=70, valid_points=ok_points, with_invalid=True),
                tokens_in=200,
                tokens_out=120,
            ),
            text_response(json.dumps(extraction, ensure_ascii=False), tokens_in=150, tokens_out=80),  # doc_ok extract
            text_response(_screen(True, 80)),  # doc_dup screen
            text_response(_analysis(key, importance=70, novelty=50, valid_points=dup_points)),  # doc_dup analyze
            text_response(_screen(False, 10)),  # doc_irrelevant screen
            text_response(_screen(True, 75)),  # doc_low screen
            # doc_low analyze：final=38.75 < 40 → rejected
            text_response(_analysis(key, importance=20, novelty=20, valid_points=low_points)),
        ]
    )
    embeddings = FakeEmbeddings()
    with SessionLocal() as db:
        run_id = create_run(db, goal=f"分析待处理资讯 {key}", settings=settings).id
        run = db.get(AgentRun, run_id)
        run.status = "running"
        db.commit()
        ctx = AgentContext(
            agent_name="analyst",
            goal="测试分析批次",
            run_id=run_id,
            token_budget=60_000,
            max_steps=60,
            params={
                "raw_document_ids": [doc_ok, doc_dup, doc_irrelevant, doc_low, doc_dupflag],
                "limit": 5,
            },
            db=db,
        )
        agent = AnalystAgent(
            settings=settings,
            llm=llm,
            embeddings=embeddings,
            content_loader=lambda doc: contents.get(doc.id, ""),
        )
        result = agent.run(ctx, action="analyze_batch")
        assert result["documents_scanned"] == 5
        assert result["analyzed"] == 1 and result["l4_duplicates"] == 1
        assert result["skipped_marked_duplicates"] == 1 and result["failures"] == []
        run = db.get(AgentRun, run_id)
        run.status = "succeeded"
        run.finished_at = datetime.now(UTC)
        db.commit()

    with SessionLocal() as db:
        # ---------- 评分与决策 ----------
        art_ok = db.scalar(select(Article).where(Article.raw_document_id == doc_ok))
        assert art_ok is not None and art_ok.status == "analyzed"
        # credibility(T1)=95 → final = 0.45*82 + 0.30*70 + 0.25*95 = 81.65
        assert float(art_ok.final_score) == pytest.approx(81.65, abs=0.01)
        assert float(art_ok.credibility_score) == 95.0
        assert art_ok.category == "model" and art_ok.tags == ["llm", "release"]
        assert art_ok.model_version == "fake" and art_ok.prompt_version == "analyst.v2"
        assert art_ok.body_text is None  # store_full_text=false 不存正文
        assert art_ok.analyzed_at is not None
        # 证据校验：3 条输入中 2 条逐字证据保留，编造证据被丢弃
        assert len(art_ok.key_points) == 2
        assert all("下月全面开源" not in p["evidence"] for p in art_ok.key_points)
        raw_meta = db.get(RawDocument, doc_ok).raw_meta
        assert raw_meta["analysis"]["evidence_dropped"] == 1 and raw_meta["analysis"]["decision"] == "featured"
        assert raw_meta["analysis"]["final_score"] == pytest.approx(81.65, abs=0.01)

        # ---------- 分块 / 向量 / tsv ----------
        chunks = db.scalars(
            select(ArticleChunk).where(ArticleChunk.article_id == art_ok.id).order_by(ArticleChunk.chunk_index)
        ).all()
        assert len(chunks) >= 1
        assert chunks[0].embedding_model == "bge-m3" and len(chunks[0].embedding) == 1024
        row = db.execute(
            text(
                "SELECT embedding::text AS emb, tsv::text AS tsv FROM article_chunks WHERE id = :cid"
            ),
            {"cid": chunks[0].id},
        ).first()
        assert row.emb.startswith("[") and row.emb.count(",") == 1023
        assert "模型" in row.tsv  # jieba 分词写入 tsv
        kw_hit = db.execute(
            text("SELECT count(*) FROM article_chunks WHERE article_id = :aid AND tsv @@ plainto_tsquery('simple', '模型')"),
            {"aid": art_ok.id},
        ).scalar()
        assert kw_hit >= 1
        # 向量检索：以该块向量查询最近邻应命中自身文章
        nearest = db.execute(
            text("SELECT article_id FROM article_chunks ORDER BY embedding <=> CAST(:v AS vector) LIMIT 1"),
            {"v": row.emb},
        ).scalar()
        assert nearest == art_ok.id

        # ---------- 实体与关系 ----------
        entities = db.scalars(select(Entity).where(Entity.canonical_name.in_([f"OpenAI-{key}", f"GPT-{key}"]))).all()
        assert len(entities) == 2
        assert {e.entity_type for e in entities} == {"company", "model"}
        links = db.scalars(select(ArticleEntity).where(ArticleEntity.article_id == art_ok.id)).all()
        assert len(links) == 2 and {link.role for link in links} == {"subject"}
        rels = db.scalars(select(EntityRelation).where(EntityRelation.article_id == art_ok.id)).all()
        assert len(rels) == 1 and rels[0].predicate == "released"  # 未知主体的关系被丢弃

        # ---------- L4 向量重复 ----------
        art_dup = db.scalar(select(Article).where(Article.raw_document_id == doc_dup))
        assert art_dup is not None and art_dup.status == "rejected"
        assert art_dup.duplicate_of == art_ok.id
        assert db.scalar(select(ArticleChunk.id).where(ArticleChunk.article_id == art_dup.id).limit(1)) is None
        assert db.scalar(select(ArticleEntity.article_id).where(ArticleEntity.article_id == art_dup.id).limit(1)) is None

        # ---------- 粗筛拒绝 / 低分拒绝 / 已标记重复跳过 ----------
        art_irr = db.scalar(select(Article).where(Article.raw_document_id == doc_irrelevant))
        assert art_irr is not None and art_irr.status == "rejected" and art_irr.final_score is None
        art_low = db.scalar(select(Article).where(Article.raw_document_id == doc_low))
        assert art_low is not None and art_low.status == "rejected"
        assert float(art_low.final_score) == pytest.approx(38.75, abs=0.01)  # 0.45*20+0.3*20+0.25*95
        assert db.scalar(select(ArticleChunk.id).where(ArticleChunk.article_id == art_low.id).limit(1)) is None
        assert db.scalar(select(Article.id).where(Article.raw_document_id == doc_dupflag)) is None

        # ---------- 运行审计与预算 ----------
        run = db.get(AgentRun, run_id)
        assert run.status == "succeeded" and run.tokens_used > 0
        steps = db.scalars(select(AgentStep).where(AgentStep.run_id == run_id).order_by(AgentStep.step_no)).all()
        analyst_tools = [s.tool_name for s in steps if s.agent_name == "analyst"]
        for expected in ("screen", "analyze", "evidence_check", "embed_chunks", "extract"):
            assert expected in analyst_tools, f"缺少审计步骤 {expected}"
        assert analyst_tools.count("screen") == 4  # doc_dupflag 在 LLM 前被跳过
        assert analyst_tools.count("extract") == 1  # 只有 81.65 分的文档进入实体关系抽取
    assert len(embeddings.calls) == 2  # doc_ok 与 doc_dup 各做一次向量化
