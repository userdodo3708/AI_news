"""阶段 3 集成测试：订阅匹配去重 + 通知投递（in_app / webhook 签名与失败）。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import delete, select

from app.core.config import Settings
from app.db.models import (
    Article,
    ArticleChunk,
    ArticleTopic,
    Notification,
    RawDocument,
    Source,
    Subscription,
    Topic,
)
from app.db.session import SessionLocal
from app.pipeline.url import url_hash
from app.services.subscriptions import (
    deliver_pending,
    ensure_default_user,
    match_and_notify,
)

pytestmark = pytest.mark.db


def _settings(**overrides) -> Settings:
    base = {
        "_env_file": None,
        "app_timezone": "Asia/Shanghai",
        "notification_max_attempts": 2,
        "notification_retry_backoff_seconds": 0,
        "subscription_scan_days": 2,
        "webhook_url": "",
        "webhook_signing_secret": "test-secret",
    }
    base.update(overrides)
    return Settings(**base)


@pytest.fixture
def phase3_env():
    key = f"p3{uuid.uuid4().hex[:8]}"
    now = datetime.now(UTC)
    with SessionLocal() as db:
        source = Source(
            name=f"Policy Source {key}",
            source_type="policy",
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
            title=f"订阅测试文章 {key}",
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
            title=f"订阅测试文章 {key}",
            summary="订阅测试摘要 OpenAI 发布新模型",
            summary_zh="订阅测试摘要：OpenAI 发布新模型",
            key_points=[{"point": "要点", "evidence": "订阅测试摘要"}],
            category="model",
            final_score=82.0,
            status="analyzed",
            analyzed_at=now,
        )
        db.add(article)
        db.flush()
        db.add(ArticleChunk(article_id=article.id, chunk_index=0, content="订阅测试正文", token_count=8))
        topic = Topic(name=f"订阅主题 {key}", slug=f"topic-{key}", origin="discovered", status="candidate")
        db.add(topic)
        db.flush()
        db.add(ArticleTopic(article_id=article.id, topic_id=topic.id, score=0.8))
        user = ensure_default_user(db, _settings())
        keyword_sub = Subscription(
            user_id=int(user.id),
            target_type="keyword",
            keyword_query=f"订阅测试 {key}",
            min_score=70,
            channel="in_app",
            frequency="realtime",
            active=True,
        )
        topic_sub = Subscription(
            user_id=int(user.id),
            target_type="topic",
            topic_id=int(topic.id),
            min_score=70,
            channel="webhook",
            frequency="daily",
            active=True,
        )
        low_sub = Subscription(
            user_id=int(user.id),
            target_type="source",
            source_id=int(source.id),
            min_score=95,
            channel="in_app",
            frequency="daily",
            active=True,
        )
        db.add_all([keyword_sub, topic_sub, low_sub])
        db.commit()
        ids = SimpleNamespace(
            key=key,
            source_id=int(source.id),
            article_id=int(article.id),
            topic_id=int(topic.id),
            keyword_sub_id=int(keyword_sub.id),
            topic_sub_id=int(topic_sub.id),
            low_sub_id=int(low_sub.id),
        )
    yield ids

    with SessionLocal() as db:
        sub_ids = [ids.keyword_sub_id, ids.topic_sub_id, ids.low_sub_id]
        db.execute(delete(Notification).where(Notification.subscription_id.in_(sub_ids)))
        db.execute(delete(Subscription).where(Subscription.id.in_(sub_ids)))
        db.execute(delete(ArticleTopic).where(ArticleTopic.article_id == ids.article_id))
        db.execute(delete(ArticleChunk).where(ArticleChunk.article_id == ids.article_id))
        db.execute(delete(Article).where(Article.id == ids.article_id))
        db.execute(delete(Topic).where(Topic.id == ids.topic_id))
        db.execute(delete(RawDocument).where(RawDocument.url.contains(ids.key)))
        db.execute(delete(Source).where(Source.id == ids.source_id))
        db.commit()


def test_match_creates_notifications_and_dedupes(phase3_env):
    settings = _settings()
    with SessionLocal() as db:
        first = match_and_notify(db, settings, since=datetime.now(UTC) - timedelta(hours=2))
        assert first["created"] >= 2  # keyword + topic 命中，低分 source 不命中
        second = match_and_notify(db, settings, since=datetime.now(UTC) - timedelta(hours=2))
        assert second["created"] == 0 and second["skipped_duplicate"] >= 1

        rows = db.scalars(
            select(Notification).where(Notification.article_id == phase3_env.article_id)
        ).all()
        assert len(rows) == 2
        channels = {row.channel for row in rows}
        assert channels == {"in_app", "webhook"}


def test_deliver_in_app_and_webhook_signature(phase3_env):
    settings = _settings(webhook_url="https://hooks.example.com/ai-radar")
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with SessionLocal() as db:
        match_and_notify(db, settings, since=datetime.now(UTC) - timedelta(hours=2))
        result = deliver_pending(db, settings, client=client, sleep=lambda _seconds: None)
        assert result["sent"] >= 2
        rows = db.scalars(select(Notification).where(Notification.article_id == phase3_env.article_id)).all()
        assert all(row.status == "sent" for row in rows)
        in_app = [row for row in rows if row.channel == "in_app"]
        assert in_app and in_app[0].sent_at is not None
    client.close()
    assert seen, "webhook 通道应发出请求"
    signature = seen[0].headers.get("X-AI-Radar-Signature")
    assert signature and signature.startswith("sha256=")


def test_webhook_failure_marks_failed_with_error(phase3_env):
    settings = _settings(webhook_url="https://hooks.example.com/fail", notification_max_attempts=3)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "boom"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with SessionLocal() as db:
        match_and_notify(db, settings, since=datetime.now(UTC) - timedelta(hours=2))
        result = deliver_pending(db, settings, client=client, sleep=lambda _seconds: None)
        assert result["failed"] >= 1
        failed = db.scalars(
            select(Notification).where(
                Notification.article_id == phase3_env.article_id, Notification.channel == "webhook"
            )
        ).all()
        assert failed and failed[0].status == "failed"
        assert "HTTP 500" in (failed[0].error or "")
        assert failed[0].attempt_count == 1
        # 超过最大尝试次数后不再重复投递
        failed[0].attempt_count = 3
        db.commit()
        skipped = deliver_pending(db, settings, client=client, sleep=lambda _seconds: None)
        assert skipped["skipped"] >= 1
    client.close()


def test_match_triggers_targeted_reconcile_once(phase3_env):
    """TD-D24：新通知创建时触发一次定向复核回调；重复轮次不再触发。"""
    captured: list[dict] = []
    with SessionLocal() as db:
        first = match_and_notify(
            db,
            _settings(),
            since=datetime.now(UTC) - timedelta(hours=2),
            reconcile_trigger=captured.append,
        )
        assert first["created"] >= 2
        assert first["reconcile"]["triggered"] is True
        assert len(captured) == 1
        payload = captured[0]
        assert phase3_env.article_id in payload["article_ids"]
        assert phase3_env.topic_id in payload["topic_ids"]
        assert len(payload["article_ids"]) <= 20 and len(payload["topic_ids"]) <= 20

        second = match_and_notify(
            db,
            _settings(),
            since=datetime.now(UTC) - timedelta(hours=2),
            reconcile_trigger=captured.append,
        )
        assert second["created"] == 0
        assert second["reconcile"]["triggered"] is False
        assert len(captured) == 1


def test_match_reconcile_trigger_error_does_not_break_matching(phase3_env):
    def boom(_payload):
        raise RuntimeError("queue down")

    with SessionLocal() as db:
        result = match_and_notify(
            db,
            _settings(),
            since=datetime.now(UTC) - timedelta(hours=2),
            reconcile_trigger=boom,
        )
        assert result["created"] >= 2
        assert result["reconcile"]["triggered"] is False
        assert "queue down" in result["reconcile"]["error"]


def test_match_without_trigger_keeps_legacy_behavior(phase3_env):
    with SessionLocal() as db:
        result = match_and_notify(db, _settings(), since=datetime.now(UTC) - timedelta(hours=2))
        assert result["created"] >= 2
        assert result["reconcile"]["triggered"] is False
