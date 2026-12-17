"""阶段 1 集成测试（真实 PostgreSQL + FakeLLM/FakeEmbeddings）：
混合检索（关键词 + 向量 RRF）→ 日报生成 → Reviewer 引用/证据校验 → 问答引用 → 读取 API。
"""

from __future__ import annotations

import hashlib
import math
import random
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text

from app.agents.report import ReportAgent
from app.agents.reviewer import ReviewerAgent
from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.db.models import (
    AgentRun,
    Article,
    ArticleChunk,
    RawDocument,
    Report,
    ReportCitation,
    Review,
    Source,
    User,
)
from app.db.session import SessionLocal, get_db
from app.main import app as fastapi_app
from app.pipeline.url import url_hash
from app.runtime.context import AgentContext
from app.services.runs import create_run
from app.services.search import SearchFilters, hybrid_search
from tests.fakes import FakeLLM, text_response

pytestmark = pytest.mark.db


def _fake_vector(text: str, *, model_token: bool) -> list[float]:
    seed = "model" if model_token else "other"
    rnd = random.Random(hashlib.sha256(seed.encode()).hexdigest())
    vec = [rnd.gauss(0.0, 1.0) for _ in range(1024)]
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


class FakeEmbeddings:
    def embed_texts(self, texts: list[str], *, batch_size: int = 8) -> list[list[float]]:
        return [_fake_vector(t, model_token="模型" in t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return _fake_vector(text, model_token="模型" in text)


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        app_timezone="Asia/Shanghai",
        embedding_model="bge-m3",
        embedding_dim=1024,
        default_token_budget=60_000,
    )


@pytest.fixture
def phase1_env():
    key = f"p1{uuid.uuid4().hex[:8]}"
    now = datetime.now(UTC)
    with SessionLocal() as db:
        source_t1 = Source(
            name=f"T1 Source {key}",
            source_type="official_blog",
            homepage_url=f"https://{key}.t1.example.com",
            fetch_method="rss",
            language="zh",
            credibility_tier=1,
            source_weight=1.0,
            fetch_interval_minutes=60,
            store_full_text=False,
            enabled=True,
            config={"seed_key": key},
        )
        source_t3 = Source(
            name=f"T3 Source {key}",
            source_type="community",
            homepage_url=f"https://{key}.t3.example.com",
            fetch_method="rss",
            language="zh",
            credibility_tier=3,
            source_weight=0.5,
            fetch_interval_minutes=60,
            store_full_text=False,
            enabled=True,
            config={"seed_key": key},
        )
        db.add_all([source_t1, source_t3])
        db.commit()
        db.refresh(source_t1)
        db.refresh(source_t3)

        def add_article(source: Source, title: str, content: str, score: float) -> int:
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
                raw_meta={"summary": content[:120]},
            )
            db.add(doc)
            db.flush()
            article = Article(
                raw_document_id=doc.id,
                source_id=source.id,
                url=url,
                title=title,
                summary=f"{title} 摘要",
                summary_zh=f"{title} 中文摘要",
                key_points=[{"point": "要点", "evidence": content[:40]}],
                category="model",
                tags=["llm"],
                importance_score=80,
                novelty_score=70,
                credibility_score=95 if source.credibility_tier == 1 else 55,
                final_score=score,
                status="analyzed",
                analyzed_at=now,
            )
            db.add(article)
            db.flush()
            chunk = ArticleChunk(
                article_id=article.id,
                chunk_index=0,
                content=content,
                token_count=len(content) // 4,
                embedding=_fake_vector(content, model_token="模型" in content),
                embedding_model="bge-m3",
            )
            db.add(chunk)
            db.flush()
            db.execute(
                text("UPDATE article_chunks SET tsv = to_tsvector('simple', :tok) WHERE id = :cid"),
                {"tok": content, "cid": chunk.id},
            )
            db.commit()
            return article.id

        good_id = add_article(
            source_t1,
            f"模型发布 {key}",
            "模型发布：OpenAI 发布新模型，推理能力提升，支持工具调用。",
            82.0,
        )
        unverified_id = add_article(
            source_t3,
            f"社区传闻 {key}",
            "社区传闻：某团队将开源新的智能体框架，尚未获得官方确认。",
            55.0,
        )

        # 写接口/审核接口已接入 RBAC：测试使用 editor 角色的 access token
        editor = User(
            email=f"editor-{key}@ai-radar.local",
            display_name="测试编辑",
            role="editor",
            password_hash=hash_password("test-pass"),
            is_active=True,
        )
        db.add(editor)
        db.commit()
        db.refresh(editor)
        editor_headers = {"Authorization": f"Bearer {create_access_token(editor, get_settings())}"}
    yield SimpleNamespace(
        key=key,
        source_t1=source_t1.id,
        source_t3=source_t3.id,
        good_id=good_id,
        unverified_id=unverified_id,
        editor_headers=editor_headers,
    )

    with SessionLocal() as db:
        run_ids = [r[0] for r in db.execute(select(AgentRun.id).where(AgentRun.goal.like(f"%{key}%"))).all()]
        report_ids = (
            [r[0] for r in db.execute(select(Report.id).where(Report.agent_run_id.in_(run_ids))).all()]
            if run_ids
            else []
        )
        article_ids = [r[0] for r in db.execute(select(Article.id).where(Article.title.like(f"%{key}%"))).all()]
        if report_ids:
            db.execute(delete(Review).where(Review.target_type == "report", Review.target_id.in_(report_ids)))
            db.execute(delete(Report).where(Report.id.in_(report_ids)))
        if article_ids:
            db.execute(delete(Review).where(Review.target_type == "article", Review.target_id.in_(article_ids)))
            db.execute(delete(Article).where(Article.id.in_(article_ids)))
        db.execute(delete(RawDocument).where(RawDocument.url.like(f"%{key}%")))
        db.execute(delete(Source).where(Source.name.like(f"%{key}%")))
        if run_ids:
            db.execute(delete(AgentRun).where(AgentRun.id.in_(run_ids)))
        db.execute(delete(User).where(User.email == f"editor-{key}@ai-radar.local"))
        db.commit()


def _ctx(db, run_id: int, params: dict) -> AgentContext:
    return AgentContext(
        agent_name="report",
        goal="阶段1测试",
        run_id=run_id,
        token_budget=60_000,
        max_steps=40,
        params=params,
        db=db,
    )


def test_phase1_search_report_review_qa_and_api(phase1_env):
    settings = _settings()
    embeddings = FakeEmbeddings()
    with SessionLocal() as db:
        result = hybrid_search(
            db,
            settings,
            "模型发布",
            filters=SearchFilters(source_id=phase1_env.source_t1),
            top_k=3,
            embeddings=embeddings,
        )
        assert result["results"] and result["vector_ok"] is True
        assert result["results"][0]["article_id"] == phase1_env.good_id
        assert int(result["results"][0]["article_id"]) == phase1_env.good_id

        run = create_run(db, goal=f"阶段1报告 {phase1_env.key}", trigger_type="user", settings=settings)
        run.status = "running"
        db.commit()
        report_agent = ReportAgent(settings=settings, llm=FakeLLM([]), embeddings=embeddings)
        out = report_agent.run(_ctx(db, run.id, {"report_type": "daily", "min_score": 40}), action="generate_report")
        assert out["report_id"] and out["articles"] >= 2 and out["citations"] >= 2
        report = db.get(Report, out["report_id"])
        assert report.status == "reviewing"
        assert str(phase1_env.key) in report.title or "每日简报" in report.title
        assert f"模型发布 {phase1_env.key}" in report.content_md
        citations = db.scalars(
            select(ReportCitation).where(ReportCitation.report_id == report.id).order_by(ReportCitation.ref_no)
        ).all()
        citation_ids = [c.article_id for c in citations]
        assert phase1_env.good_id in citation_ids and phase1_env.unverified_id in citation_ids
        assert "## 待证实" in report.content_md

        reviewer = ReviewerAgent(settings=settings)
        reviewed = reviewer.run(
            _ctx(
                db,
                run.id,
                {"target_type": "report", "target_id": report.id, "check_types": ["citation_check", "dedup_check"]},
            ),
            action="review",
        )
        assert reviewed["verdict"] == "pass" and report.status == "reviewing"
        assert db.scalar(select(Review.id).where(Review.target_id == report.id)) is not None

        qa_llm = FakeLLM([text_response("根据资料，模型发布了新能力[1]。", tokens_in=20, tokens_out=8)])
        qa_agent = ReportAgent(settings=settings, llm=qa_llm, embeddings=embeddings)
        qa = qa_agent.run(
            _ctx(
                db,
                run.id,
                {"question": "模型发布了什么能力", "top_k": 3, "source_id": phase1_env.source_t1},
            ),
            action="qa",
        )
        assert qa["citations"] and qa["citations"][0]["article_id"] == phase1_env.good_id
        assert "[1]" in qa["answer"]

        # 读取 API（真实 PG，覆盖 articles/sources/reports/reviews）
        def override_db():
            with SessionLocal() as session:
                yield session

        fastapi_app.dependency_overrides[get_db] = override_db
        try:
            client = TestClient(fastapi_app)
            articles = client.get("/api/v1/articles", params={"source_id": phase1_env.source_t1})
            assert articles.status_code == 200 and articles.json()["total"] >= 1
            detail = client.get(f"/api/v1/articles/{phase1_env.good_id}")
            assert detail.status_code == 200 and detail.json()["key_points"]
            sources = client.get("/api/v1/sources")
            assert sources.status_code == 200 and sources.json()["total"] >= 2
            report_resp = client.get(f"/api/v1/reports/{report.id}")
            assert report_resp.status_code == 200 and report_resp.json()["citations"]
            pending = client.get("/api/v1/reviews/pending", headers=phase1_env.editor_headers)
            assert pending.status_code == 200 and isinstance(pending.json()["reports"], list)
        finally:
            fastapi_app.dependency_overrides.clear()

        # 悬空引用 → Reviewer fail，报告置 rejected
        report.content_md = "# 坏报告\n\n只有一个悬空引用[99]。"
        db.commit()
        bad = reviewer.run(
            _ctx(db, run.id, {"target_type": "report", "target_id": report.id, "check_types": ["citation_check"]}),
            action="review",
        )
        assert bad["verdict"] == "fail" and report.status == "rejected"


def test_article_interpretation_and_recommendations_db(phase1_env, monkeypatch):
    """FR-RPT-01：重点推荐列表 + 单条解读（LLM / 待证实降级 / 模板降级）与缓存读取。"""
    import json

    import app.api.v1.articles as articles_api

    good_content = "模型发布：OpenAI 发布新模型，推理能力提升，支持工具调用。"

    def _payload(**overrides):
        payload = {
            "headline": "OpenAI 发布推理与工具调用更强的新模型",
            "what_happened": "OpenAI 发布新模型，推理能力提升并支持工具调用。",
            "why_it_matters": ["推理能力提升，有利于智能体应用"],
            "key_points": [
                {"point": "推理能力提升", "evidence": good_content[:30]},
                {"point": "编造要点", "evidence": "材料中并不存在的证据片段内容"},
            ],
            "who_should_care": ["AI 应用开发者"],
            "reliability_note": "来源为 T1 一手来源。",
            "recommendation": "重点关注",
        }
        payload.update(overrides)
        return json.dumps(payload, ensure_ascii=False)

    fake_llm = FakeLLM([text_response(_payload(), tokens_in=120, tokens_out=80)])
    monkeypatch.setattr(articles_api, "LLMClient", lambda settings: fake_llm)

    def override_db():
        with SessionLocal() as session:
            yield session

    fastapi_app.dependency_overrides[get_db] = override_db
    try:
        client = TestClient(fastapi_app)

        # 重点推荐：good_id ≥ 75 为重点推荐；未生成解读时 interpretation_report_id 为空
        rec = client.get("/api/v1/articles/recommended", params={"days": 0, "min_score": 60})
        assert rec.status_code == 200
        rec_body = rec.json()
        good_item = next(item for item in rec_body["items"] if item["id"] == phase1_env.good_id)
        assert good_item["recommendation"]["level"] == "重点推荐"
        assert good_item["recommendation"]["is_featured"] is True
        assert any("82.00" in reason for reason in good_item["recommendation"]["reasons"])
        assert good_item["interpretation_report_id"] is None

        # 尚未生成解读 → 404
        assert client.get(f"/api/v1/articles/{phase1_env.good_id}/interpretation").status_code == 404
        assert client.post("/api/v1/articles/99999999/interpret", headers=phase1_env.editor_headers).status_code == 404

        # 生成单条解读（LLM 输出 1 条合法证据 + 1 条编造证据被丢弃）
        resp = client.post(f"/api/v1/articles/{phase1_env.good_id}/interpret", headers=phase1_env.editor_headers)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        report_id = body["report_id"]
        assert body["run_id"] and body["generation_method"] == "llm"
        assert body["interpretation"]["recommendation"] == "重点关注"
        assert body["interpretation"]["evidence_dropped"] == 1
        assert len(body["interpretation"]["key_points"]) == 1
        assert body["status"] == "reviewing"
        assert body["review"]["verdict"] == "pass"
        assert body["citations"][0]["article_id"] == phase1_env.good_id
        assert "单篇解读｜" in body["content_md"] and "[1]" in body["content_md"]

        with SessionLocal() as db:
            report = db.get(Report, report_id)
            assert report is not None and report.report_type == "custom" and report.status == "reviewing"
            citations = db.scalars(select(ReportCitation).where(ReportCitation.report_id == report_id)).all()
            assert [(c.ref_no, c.article_id) for c in citations] == [(1, phase1_env.good_id)]
            review = db.scalar(
                select(Review).where(Review.target_type == "report", Review.target_id == report_id).limit(1)
            )
            assert review is not None and review.check_type == "citation_check" and review.verdict == "pass"
            run = db.get(AgentRun, body["run_id"])
            assert run is not None and run.status == "succeeded" and run.tokens_used == 200
            assert run.langfuse_trace_id

        # GET 缓存解读（结构化还原）
        cached = client.get(f"/api/v1/articles/{phase1_env.good_id}/interpretation")
        assert cached.status_code == 200
        cached_body = cached.json()
        assert cached_body["report_id"] == report_id
        assert cached_body["generation_method"] == "llm"
        assert cached_body["interpretation"]["headline"] == body["interpretation"]["headline"]
        assert cached_body["interpretation"]["key_points"] == body["interpretation"]["key_points"]
        assert cached_body["citations"][0]["ref_no"] == 1

        # 推荐列表回显最新解读报告 id
        rec2 = client.get("/api/v1/articles/recommended", params={"days": 0, "min_score": 60})
        good_again = next(item for item in rec2.json()["items"] if item["id"] == phase1_env.good_id)
        assert good_again["interpretation_report_id"] == report_id

        # T3 待证实文章：模型给「重点关注」会被降级为「一般了解」并注明待证实
        unverified_content = "社区传闻：某团队将开源新的智能体框架，尚未获得官方确认。"
        unverified_llm = FakeLLM(
            [
                text_response(
                    _payload(
                        headline="社区传闻某团队将开源智能体框架",
                        what_happened="某团队将开源新的智能体框架，尚未获得官方确认。",
                        why_it_matters=["可能影响智能体框架生态"],
                        key_points=[{"point": "将开源新框架", "evidence": unverified_content[:30]}],
                        reliability_note="来源为社区讨论。",
                        recommendation="重点关注",
                    )
                )
            ]
        )
        monkeypatch.setattr(articles_api, "LLMClient", lambda settings: unverified_llm)
        t3_resp = client.post(
            f"/api/v1/articles/{phase1_env.unverified_id}/interpret", headers=phase1_env.editor_headers
        )
        assert t3_resp.status_code == 200, t3_resp.text
        t3_body = t3_resp.json()
        assert t3_body["interpretation"]["recommendation"] == "一般了解"
        assert "待证实" in t3_body["interpretation"]["reliability_note"]

        # 模型不可用 → 模板降级，并复用未发布的同一解读报告（不重复建报告）
        no_llm = FakeLLM([], available=False)
        monkeypatch.setattr(articles_api, "LLMClient", lambda settings: no_llm)
        fallback_resp = client.post(
            f"/api/v1/articles/{phase1_env.good_id}/interpret", headers=phase1_env.editor_headers
        )
        assert fallback_resp.status_code == 200, fallback_resp.text
        fallback_body = fallback_resp.json()
        assert fallback_body["generation_method"] == "template"
        assert fallback_body["report_id"] == report_id
        assert "未配置" in (fallback_body["degraded_reason"] or "")
        assert fallback_body["interpretation"]["what_happened"] == f"模型发布 {phase1_env.key} 中文摘要"
        cached2 = client.get(f"/api/v1/articles/{phase1_env.good_id}/interpretation").json()
        assert cached2["generation_method"] == "template" and cached2["report_id"] == report_id
    finally:
        fastapi_app.dependency_overrides.clear()
