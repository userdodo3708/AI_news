"""集成测试（真实 PostgreSQL + MockTransport，无外网）：
- Collector 单信源采集、L1/L2 去重、失败计数与自动停用
- LangGraph 端到端：Orchestrator 规划 → Collector 执行 → finalize
- composite 计划：人工审核 interrupt → resume 通过/驳回
"""

from __future__ import annotations

import uuid

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import delete, select

from app.agents.orchestrator import OrchestratorAgent
from app.agents.registry import AgentRegistry, default_agent_registry
from app.collectors.service import collect_source
from app.core.config import Settings
from app.db.models import AgentRun, AgentStep, CrawlRun, RawDocument, Source
from app.db.session import SessionLocal
from app.services.runs import create_run, execute_run, resume_run

pytestmark = pytest.mark.db

RSS_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>{name}</title>{items}</channel></rss>"""


def _item(title: str, link: str, body: str) -> str:
    return f"<item><title>{title}</title><link>{link}</link><description>{body}</description></item>"


def _rss_client(items: list[tuple[str, str, str]], *, feed_status: int = 200, feed_path: str = "/feed.xml") -> httpx.Client:
    xml = RSS_TEMPLATE.format(name="Test Feed", items="".join(_item(*it) for it in items))

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path == feed_path:
            return httpx.Response(feed_status, text=xml if feed_status == 200 else "error")
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


def _make_settings(**overrides) -> Settings:
    base = {
        "default_request_interval_seconds": 0.0,
        "alert_webhook_url": None,
        "collector_max_items_per_source": 10,
        "source_max_consecutive_failures": 5,
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)


@pytest.fixture
def temp_source():
    key = f"testsrc{uuid.uuid4().hex[:8]}"
    created: dict[str, list] = {"sources": [], "runs": []}

    def _create(*, feed_status: int = 200, consecutive_failures: int = 0, enabled: bool = True, feed_path: str = "/feed.xml") -> Source:
        with SessionLocal() as db:
            src = Source(
                name=f"Test Source {key}-{len(created['sources'])}",
                source_type="media",
                homepage_url=f"https://{key}-{len(created['sources'])}.test.example.com/feed.xml",
                feed_url=None,
                fetch_method="rss",
                language="en",
                credibility_tier=2,
                source_weight=0.7,
                fetch_interval_minutes=60,
                store_full_text=False,
                enabled=enabled,
                consecutive_failures=consecutive_failures,
                config={"seed_key": key, "feed_is_entry": True, "feed_path": feed_path, "feed_status": feed_status},
            )
            db.add(src)
            db.commit()
            db.refresh(src)
            created["sources"].append(src.id)
            return src

    _create.key = key  # type: ignore[attr-defined]
    yield _create
    with SessionLocal() as db:
        for sid in created["sources"]:
            db.execute(delete(RawDocument).where(RawDocument.source_id == sid))
            db.execute(delete(CrawlRun).where(CrawlRun.source_id == sid))
        db.execute(delete(AgentRun).where(AgentRun.goal.like(f"%{key}%")))
        for sid in created["sources"]:
            db.execute(delete(Source).where(Source.id == sid))
        db.commit()


def test_collect_source_dedup_and_failure_db(temp_source):
    settings = _make_settings()
    src = temp_source()
    body = "这是一段用于去重测试的正文内容，" * 8
    items = [
        ("Post A", "https://test.example.com/a?utm_source=rss", body),
        ("Post B", "https://test.example.com/b", "另一篇完全不同的内容，" * 8),
        ("Post A copy", "https://test.example.com/a-copy", body),  # 内容与 A 相同 → L2 内容哈希重复
    ]
    with SessionLocal() as db:
        source = db.get(Source, src.id)
        outcome = collect_source(db, source, settings=settings, client=_rss_client(items))
        assert outcome.status == "success"
        assert outcome.items_found == 3 and outcome.items_new == 2 and outcome.duplicates == 1
        assert len(outcome.new_document_ids) == 2
        docs = db.scalars(select(RawDocument).where(RawDocument.source_id == src.id).order_by(RawDocument.id)).all()
        assert len(docs) == 3
        assert docs[0].canonical_url == "https://test.example.com/a"  # utm 参数已去除
        assert docs[0].raw_meta.get("dedup") is None and docs[0].content_hash
        assert docs[2].raw_meta["dedup"]["level"] == "content_hash"
        assert docs[2].raw_meta["dedup"]["duplicate_of"] == docs[0].id
        crawl = db.get(CrawlRun, outcome.crawl_run_id)
        assert crawl.status == "success" and crawl.items_found == 3 and crawl.items_new == 2
        assert source.last_status == "success" and source.consecutive_failures == 0

        # 第二次抓取：同一批 URL 全部 L1 命中，不新增记录
        again = collect_source(db, source, settings=settings, client=_rss_client(items))
        assert again.status == "success" and again.items_new == 0 and again.duplicates == 3
        assert len(db.scalars(select(RawDocument).where(RawDocument.source_id == src.id)).all()) == 3

    # 连续失败达到阈值 → 自动停用
    failing_src = temp_source(consecutive_failures=1)
    strict = _make_settings(source_max_consecutive_failures=2)
    with SessionLocal() as db:
        source = db.get(Source, failing_src.id)
        failed = collect_source(db, source, settings=strict, client=_rss_client(items, feed_status=500))
        assert failed.status == "failed" and failed.error
        assert source.consecutive_failures == 2 and source.enabled is False
        assert db.get(CrawlRun, failed.crawl_run_id).status == "failed"


def test_collect_source_robots_disallowed_disables_source(temp_source):
    src = temp_source()
    settings = _make_settings()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /\n")
        return httpx.Response(200, text="should not be fetched")

    with SessionLocal() as db:
        source = db.get(Source, src.id)
        outcome = collect_source(db, source, settings=settings, client=httpx.Client(transport=httpx.MockTransport(handler)))
        assert outcome.status == "failed" and "robots" in (outcome.error or "")
        assert source.robots_allowed is False and source.enabled is False and source.last_status == "blocked"


class _DummyAgent:
    def __init__(self, name: str) -> None:
        self.name = name
        self.calls: list[tuple[str, str | None]] = []

    def run(self, ctx, action=None, **_):
        self.calls.append((ctx.node_id, action))
        assert ctx.upstream is not None
        return {"action": action, "ok": True, "node_id": ctx.node_id}


def _collect_items():
    return [
        ("Post A", "https://test.example.com/a", "正文内容 A 用于端到端测试，" * 8),
        ("Post B", "https://test.example.com/b", "正文内容 B 用于端到端测试，" * 8),
    ]


def test_graph_collect_run_end_to_end_db(temp_source):
    src = temp_source()
    settings = _make_settings()
    key = temp_source.key
    registry = default_agent_registry(
        settings=settings,
        client_factory=lambda: _rss_client(_collect_items()),
    )
    with SessionLocal() as db:
        run = create_run(db, goal=f"抓取 {key} 最新资讯，最多 2 条", settings=settings)
        run_id = run.id
    status = execute_run(run_id, settings=settings, registry=registry, checkpointer=InMemorySaver())
    assert status == "succeeded"
    with SessionLocal() as db:
        run = db.get(AgentRun, run_id)
        assert run.status == "succeeded" and run.error is None
        assert run.plan["intent"] == "collect" and run.plan["nodes"][0]["agent"] == "collector"
        assert run.plan["nodes"][0]["params"].get("source_keys") == [key]
        assert run.checkpoint["completed_nodes"] == ["n1"]
        steps = db.scalars(select(AgentStep).where(AgentStep.run_id == run_id).order_by(AgentStep.step_no)).all()
        assert [s.agent_name for s in steps] == ["orchestrator", "collector"]
        assert steps[1].tool_name == "collect_source" and steps[1].status == "ok"
        assert steps[1].output["items_new"] == 2
        docs = db.scalars(select(RawDocument).where(RawDocument.source_id == src.id)).all()
        assert len(docs) == 2
    # 清理该测试创建的 run 关联数据由 fixture 处理（goal 含 key）


def test_composite_run_interrupt_and_resume_db(temp_source):
    temp_source()
    settings = _make_settings()
    key = temp_source.key
    registry = default_agent_registry(settings=settings, client_factory=lambda: _rss_client(_collect_items()))
    analyst, knowledge, trend, report, reviewer = (
        _DummyAgent("analyst"),
        _DummyAgent("knowledge"),
        _DummyAgent("trend"),
        _DummyAgent("report"),
        _DummyAgent("reviewer"),
    )
    registry.register("analyst", analyst)
    registry.register("knowledge", knowledge)
    registry.register("trend", trend)
    registry.register("report", report)
    registry.register("reviewer", reviewer)
    cp = InMemorySaver()
    goal = f"帮我抓取 {key} 过去 7 天重要资讯，整理入库，分析本周趋势，并生成周报，最多 2 条"

    with SessionLocal() as db:
        run1 = create_run(db, goal=goal, settings=settings)
        run2 = create_run(db, goal=goal, settings=settings)
        run1_id, run2_id = run1.id, run2.id

    # 第一次执行：collector → analyst → knowledge → trend → report → reviewer 完成，进入人工审核中断
    assert execute_run(run1_id, settings=settings, registry=registry, checkpointer=cp) == "waiting_review"
    with SessionLocal() as db:
        run = db.get(AgentRun, run1_id)
        assert run.status == "waiting_review" and run.checkpoint["interrupt"][0]["type"] == "human_review"
        assert run.plan["requires_human_review"] is True
    assert analyst.calls == [("n2", "analyze_batch")]
    assert knowledge.calls == [("n3", "ingest")]
    assert trend.calls == [("n4", "weekly_trends")] and report.calls == [("n5", "generate_report")]
    assert reviewer.calls == [("n6", "review")]

    # 人工通过 → 继续到 finalize
    assert resume_run(run1_id, decision="approve", settings=settings, registry=registry, checkpointer=cp) == "succeeded"
    with SessionLocal() as db:
        run = db.get(AgentRun, run1_id)
        assert run.status == "succeeded" and run.checkpoint["human_decision"] == "approve"

    # 第二个任务：人工驳回 → failed
    assert execute_run(run2_id, settings=settings, registry=registry, checkpointer=cp) == "waiting_review"
    assert resume_run(run2_id, decision="reject", settings=settings, registry=registry, checkpointer=cp) == "failed"
    with SessionLocal() as db:
        assert db.get(AgentRun, run2_id).error == "人工审核驳回"


def test_unimplemented_agent_fails_run_with_clear_error(temp_source):
    temp_source()
    settings = _make_settings()
    key = temp_source.key
    registry = AgentRegistry()
    registry.register("orchestrator", OrchestratorAgent(settings=settings))
    from app.agents.registry import PendingAgent

    registry.register("analyst", PendingAgent("analyst"))
    with SessionLocal() as db:
        # goal 带 key 以便 fixture 清理；仍命中 analyze 意图（“分析/摘要”）
        run_id = create_run(db, goal=f"帮我做一次文章摘要分析 {key}", settings=settings).id
    assert execute_run(run_id, settings=settings, registry=registry, checkpointer=InMemorySaver()) == "failed"
    with SessionLocal() as db:
        run = db.get(AgentRun, run_id)
        assert run.status == "failed" and "尚未实现" in (run.error or "")
