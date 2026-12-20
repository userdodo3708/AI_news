"""专题报告 DB 集成测试（TD-04）：时间线/对比模板、LLM 编辑摘要与引用校验、模板降级。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, select

from app.agents.report import ReportAgent
from app.core.config import Settings
from app.db.models import (
    AgentRun,
    AgentStep,
    Article,
    ArticleChunk,
    ArticleTopic,
    RawDocument,
    Report,
    ReportCitation,
    Review,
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
        "app_timezone": "Asia/Shanghai",
        "embedding_model": "bge-m3",
        "embedding_dim": 1024,
        "default_token_budget": 60_000,
    }
    base.update(overrides)
    return Settings(**base)


@pytest.fixture
def topic_report_env():
    key = f"tr{uuid.uuid4().hex[:8]}"
    now = datetime.now(UTC)
    with SessionLocal() as db:
        source = Source(
            name=f"Topic Report Source {key}",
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
        topic = Topic(name=f"Agent 记忆 {key}", slug=f"topic-{key}", origin="discovered", status="candidate")
        db.add(topic)
        db.flush()

        def add_article(title: str, summary: str, score: float, days_ago: int) -> Article:
            url = f"https://{key}.example.com/{uuid.uuid4().hex[:8]}"
            when = now - timedelta(days=days_ago)
            doc = RawDocument(
                source_id=source.id,
                url=url,
                canonical_url=url,
                url_hash=url_hash(url),
                title=title,
                published_at=when,
                fetched_at=when,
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
                key_points=[{"point": "要点", "evidence": summary[:10]}],
                category="model",
                tags=[key],
                importance_score=score,
                novelty_score=80.0,
                credibility_score=95.0,
                final_score=score,
                status="analyzed",
                analyzed_at=when,
                published_at=when,
            )
            db.add(article)
            db.flush()
            db.add(ArticleChunk(article_id=article.id, chunk_index=0, content=summary, token_count=8))
            db.add(ArticleTopic(article_id=article.id, topic_id=topic.id, score=0.9))
            db.commit()
            return article

        first = add_article(f"Agent 长期记忆模型发布 {key}", "发布支持长程记忆的 Agent 模型。", 88.0, 3)
        second = add_article(f"Agent 长期记忆评测开源 {key}", "开源 Agent 记忆评测基准与工具链。", 77.0, 1)
        db.commit()
        ids = {
            "key": key,
            "source_id": int(source.id),
            "topic_id": int(topic.id),
            "first_id": int(first.id),
            "second_id": int(second.id),
        }
    yield ids
    with SessionLocal() as db:
        report_ids = list(db.scalars(select(Report.id).where(Report.title.like(f"%{ids['key']}%"))).all())
        article_ids = list(db.scalars(select(Article.id).where(Article.title.like(f"%{ids['key']}%"))).all())
        run_ids = list(db.scalars(select(AgentRun.id).where(AgentRun.goal.like(f"%{ids['key']}%"))).all())
        if report_ids:
            db.execute(delete(Review).where(Review.target_type == "report", Review.target_id.in_(report_ids)))
            db.execute(delete(ReportCitation).where(ReportCitation.report_id.in_(report_ids)))
            db.execute(delete(Report).where(Report.id.in_(report_ids)))
        if article_ids:
            db.execute(delete(ArticleTopic).where(ArticleTopic.article_id.in_(article_ids)))
            db.execute(delete(ArticleChunk).where(ArticleChunk.article_id.in_(article_ids)))
            db.execute(delete(Article).where(Article.id.in_(article_ids)))
        if run_ids:
            db.execute(delete(AgentStep).where(AgentStep.run_id.in_(run_ids)))
            db.execute(delete(AgentRun).where(AgentRun.id.in_(run_ids)))
        db.execute(delete(Topic).where(Topic.slug.like(f"%{ids['key']}%")))
        db.execute(delete(RawDocument).where(RawDocument.url.contains(ids["key"])))
        db.execute(delete(Source).where(Source.id == ids["source_id"]))
        db.commit()


def _ctx(db, run_id: int, key: str, topic_id: int) -> AgentContext:
    return AgentContext(
        agent_name="report",
        goal=f"生成专题报告 topic_id={topic_id}：Agent 记忆 {key}",
        run_id=run_id,
        node_id="n1",
        token_budget=60_000,
        max_steps=10,
        params={
            "report_type": "topic",
            "topic_id": topic_id,
            "focus": f"Agent 记忆 {key}",
            "min_score": 40,
        },
        db=db,
    )


def test_topic_report_with_llm_editorial_and_citations(topic_report_env):
    settings = _settings()
    key = topic_report_env["key"]
    with SessionLocal() as db:
        run = create_run(db, goal=f"生成专题报告：Agent 记忆 {key}", trigger_type="user", settings=settings)
        llm = FakeLLM([text_response("编辑摘要：模型发布推动 Agent 记忆能力升级[1]，评测工具同步开源[2]。")])
        agent = ReportAgent(settings=settings, llm=llm)
        out = agent.run(_ctx(db, run.id, key, topic_report_env["topic_id"]), "generate_report")

        assert out["report_type"] == "topic"
        assert out["editorial_method"] == "llm"
        assert out["articles"] == 2 and out["citations"] == 2
        assert out["title"].startswith("AI Radar 专题报告｜Agent 记忆")
        report = db.get(Report, out["report_id"])
        assert report is not None and report.report_type == "topic" and report.status == "reviewing"
        assert report.topic_id == topic_report_env["topic_id"]
        assert "## 编辑摘要" in report.content_md and "模型发布推动 Agent 记忆能力升级[1]" in report.content_md
        assert "## 时间线" in report.content_md and "## 对比与观察" in report.content_md
        citations = db.scalars(
            select(ReportCitation).where(ReportCitation.report_id == report.id).order_by(ReportCitation.ref_no)
        ).all()
        assert [c.ref_no for c in citations] == [1, 2]
        assert {c.article_id for c in citations} == {
            topic_report_env["first_id"],
            topic_report_env["second_id"],
        }
        steps = db.scalars(
            select(AgentStep.tool_name).where(
                AgentStep.run_id == run.id, AgentStep.tool_name.in_(("topic_editorial", "generate_report"))
            )
        ).all()
        assert "topic_editorial" in steps and "generate_report" in steps


def test_topic_report_falls_back_to_template_when_llm_unavailable(topic_report_env):
    settings = _settings()
    key = topic_report_env["key"]
    with SessionLocal() as db:
        run = create_run(db, goal=f"生成专题报告回退 {key}", trigger_type="user", settings=settings)
        agent = ReportAgent(settings=settings, llm=FakeLLM([], available=False))
        out = agent.run(_ctx(db, run.id, key, topic_report_env["topic_id"]), "generate_report")
        assert out["editorial_method"] == "template" and out["citations"] == 2
        report = db.get(Report, out["report_id"])
        assert report is not None and "## 编辑摘要" in report.content_md
        assert "评分最高[1]" in report.content_md
        citations = db.scalars(select(ReportCitation).where(ReportCitation.report_id == report.id)).all()
        assert len(citations) == 2
