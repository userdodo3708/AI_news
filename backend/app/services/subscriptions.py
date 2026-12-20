"""订阅匹配与通知投递（DEVELOPMENT_PLAN §6.2.8 / §8.3，三期）。

- 匹配：目标类型 topic/entity/keyword/source + 最低重要性分数；只对 `analyzed/reviewed` 且非重复文章
- 去重：同一 (subscription_id, article_id) 只生成一条 Notification
- 投递：in_app 直接 sent；email 走 SMTP（未配置则 failed 并记录原因）；webhook 带 HMAC 签名与重试
- 通知不含推测内容：只引用文章元数据与事件 id
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import smtplib
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from typing import Any

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import Article, ArticleEntity, ArticleTopic, Event, Notification, Source, Subscription, User

logger = logging.getLogger(__name__)

CHANNELS = ("in_app", "email", "webhook")
FREQUENCIES = ("realtime", "daily", "weekly")


class SubscriptionError(ValueError):
    """订阅参数不合法。"""


def ensure_default_user(db: Session, settings: Settings) -> User:
    """系统/后台任务使用的默认用户（role=editor），用于无需登录用户的订阅与测试场景。"""
    user = db.scalar(select(User).where(User.email == settings.default_user_email))
    if user is None:
        user = User(email=settings.default_user_email, display_name="系统默认用户", role="editor")
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def validate_subscription_payload(payload: dict[str, Any]) -> dict[str, Any]:
    target_type = str(payload.get("target_type") or "").strip()
    if target_type not in ("topic", "entity", "keyword", "source"):
        raise SubscriptionError("target_type 必须是 topic/entity/keyword/source")
    channel = str(payload.get("channel") or "in_app").strip()
    if channel not in CHANNELS:
        raise SubscriptionError("channel 必须是 in_app/email/webhook")
    frequency = str(payload.get("frequency") or "daily").strip()
    if frequency not in FREQUENCIES:
        raise SubscriptionError("frequency 必须是 realtime/daily/weekly")
    raw_min_score = payload.get("min_score")
    min_score = 60.0 if raw_min_score is None else float(raw_min_score)
    if min_score < 0 or min_score > 100:
        raise SubscriptionError("min_score 需在 0~100")
    keyword = (payload.get("keyword_query") or "").strip() or None
    ids = {
        "topic_id": payload.get("topic_id"),
        "entity_id": payload.get("entity_id"),
        "source_id": payload.get("source_id"),
    }
    if target_type == "keyword" and not keyword:
        raise SubscriptionError("keyword 订阅需要 keyword_query")
    if target_type != "keyword" and not ids.get(f"{target_type}_id"):
        raise SubscriptionError(f"{target_type} 订阅需要 {target_type}_id")
    return {
        "target_type": target_type,
        "topic_id": int(ids["topic_id"]) if target_type == "topic" else None,
        "entity_id": int(ids["entity_id"]) if target_type == "entity" else None,
        "source_id": int(ids["source_id"]) if target_type == "source" else None,
        "keyword_query": keyword if target_type == "keyword" else None,
        "min_score": min_score,
        "channel": channel,
        "frequency": frequency,
    }


def article_matches(
    subscription: Subscription,
    *,
    article: Article,
    topic_ids: set[int],
    entity_ids: set[int],
) -> bool:
    """纯匹配判断（便于单测）：目标命中且分数达标。"""
    if float(article.final_score or 0) < float(subscription.min_score or 0):
        return False
    if subscription.target_type == "source":
        return int(article.source_id) == int(subscription.source_id or 0)
    if subscription.target_type == "topic":
        return int(subscription.topic_id or 0) in topic_ids
    if subscription.target_type == "entity":
        return int(subscription.entity_id or 0) in entity_ids
    if subscription.target_type == "keyword":
        tokens = [token for token in str(subscription.keyword_query or "").lower().split() if token]
        if not tokens:
            return False
        haystack = " ".join(
            str(part or "").lower() for part in (article.title, article.summary, article.summary_zh)
        )
        return all(token in haystack for token in tokens)
    return False


def match_and_notify(
    db: Session,
    settings: Settings | None = None,
    *,
    since: datetime | None = None,
    limit: int = 300,
    reconcile_trigger: Callable[[dict[str, list[int]]], Any] | None = None,
) -> dict[str, Any]:
    """为活跃订阅匹配近期文章并生成待投递通知（幂等去重）。

    `reconcile_trigger`：本轮有新通知创建时调用（TD-D24），参数为
    `{"article_ids": [...], "entity_ids": [...], "topic_ids": [...]}`；由 Celery 任务/API 注入，
    服务层本身不依赖 Celery/Redis。回调异常只记录 warning，不影响匹配结果。
    """
    settings = settings or get_settings()
    now = datetime.now(UTC)
    since = since or (now - timedelta(days=settings.subscription_scan_days))
    subscriptions = db.scalars(select(Subscription).where(Subscription.active.is_(True))).all()
    if not subscriptions:
        return {"subscriptions": 0, "matched": 0, "created": 0, "skipped_duplicate": 0}

    # 频率闸门：realtime 每轮参与；daily/weekly 在上次通知后的窗口内跳过
    last_created = {
        int(row[0]): row[1]
        for row in db.execute(
            select(Notification.subscription_id, func.max(Notification.created_at))
            .where(Notification.subscription_id.in_([int(sub.id) for sub in subscriptions]))
            .group_by(Notification.subscription_id)
        ).all()
        if row[1] is not None
    }
    eligible: list[Subscription] = []
    for subscription in subscriptions:
        frequency = (subscription.frequency or "daily").lower()
        if frequency == "realtime":
            eligible.append(subscription)
            continue
        window = timedelta(days=1 if frequency == "daily" else 7)
        last = last_created.get(int(subscription.id))
        if last is not None and last.tzinfo is None:
            last = last.replace(tzinfo=UTC)
        if last is None or (now - last) >= window:
            eligible.append(subscription)
    subscriptions = eligible
    if not subscriptions:
        return {"subscriptions": 0, "matched": 0, "created": 0, "skipped_duplicate": 0}

    min_score = min(float(sub.min_score or 0) for sub in subscriptions)
    articles = db.scalars(
        select(Article)
        .where(
            Article.status.in_(("analyzed", "reviewed")),
            Article.duplicate_of.is_(None),
            Article.final_score >= min_score,
            or_(Article.analyzed_at >= since, Article.published_at >= since),
        )
        .order_by(Article.final_score.desc(), Article.id.desc())
        .limit(max(1, limit))
    ).all()
    if not articles:
        return {"subscriptions": len(subscriptions), "matched": 0, "created": 0, "skipped_duplicate": 0}

    article_ids = [int(article.id) for article in articles]
    topics: dict[int, set[int]] = {article_id: set() for article_id in article_ids}
    entities: dict[int, set[int]] = {article_id: set() for article_id in article_ids}
    for article_id, topic_id in db.execute(
        select(ArticleTopic.article_id, ArticleTopic.topic_id).where(ArticleTopic.article_id.in_(article_ids))
    ).all():
        topics[int(article_id)].add(int(topic_id))
    for article_id, entity_id in db.execute(
        select(ArticleEntity.article_id, ArticleEntity.entity_id).where(ArticleEntity.article_id.in_(article_ids))
    ).all():
        entities[int(article_id)].add(int(entity_id))

    matched: list[tuple[Subscription, Article]] = []
    for subscription in subscriptions:
        for article in articles:
            if article_matches(
                subscription,
                article=article,
                topic_ids=topics.get(int(article.id), set()),
                entity_ids=entities.get(int(article.id), set()),
            ):
                matched.append((subscription, article))

    existing = {
        (int(row[0]), int(row[1]))
        for row in db.execute(
            select(Notification.subscription_id, Notification.article_id).where(
                Notification.article_id.in_(article_ids)
            )
        ).all()
        if row[1] is not None
    }
    created = 0
    skipped = 0
    target_article_ids: set[int] = set()
    target_entity_ids: set[int] = set()
    target_topic_ids: set[int] = set()
    for subscription, article in matched:
        key = (int(subscription.id), int(article.id))
        if key in existing:
            skipped += 1
            continue
        db.add(
            Notification(
                subscription_id=int(subscription.id),
                article_id=int(article.id),
                event_id=int(article.event_id) if article.event_id else None,
                channel=subscription.channel,
                status="pending",
            )
        )
        existing.add(key)
        created += 1
        article_id = int(article.id)
        target_article_ids.add(article_id)
        if subscription.target_type == "entity" and subscription.entity_id:
            target_entity_ids.add(int(subscription.entity_id))
        elif subscription.target_type == "topic" and subscription.topic_id:
            target_topic_ids.add(int(subscription.topic_id))
        target_entity_ids |= entities.get(article_id, set())
        target_topic_ids |= topics.get(article_id, set())
    db.commit()

    reconcile: dict[str, Any] = {
        "triggered": False,
        "article_ids": sorted(target_article_ids)[:20],
        "entity_ids": sorted(target_entity_ids)[:20],
        "topic_ids": sorted(target_topic_ids)[:20],
    }
    if created and reconcile_trigger is not None:
        payload = {
            "article_ids": reconcile["article_ids"],
            "entity_ids": reconcile["entity_ids"],
            "topic_ids": reconcile["topic_ids"],
        }
        if payload["article_ids"] or payload["entity_ids"] or payload["topic_ids"]:
            try:
                reconcile["result"] = reconcile_trigger(payload)
                reconcile["triggered"] = True
            except Exception as exc:  # noqa: BLE001  触发失败不影响订阅匹配结果
                reconcile["error"] = f"{type(exc).__name__}: {exc}"[:300]
                logger.warning("订阅命中触发定向知识复核失败：%s", reconcile["error"])
    return {
        "subscriptions": len(subscriptions),
        "matched": len(matched),
        "created": created,
        "skipped_duplicate": skipped,
        "reconcile": reconcile,
    }


def _payload(db: Session, notification: Notification, subscription: Subscription) -> dict[str, Any]:
    article = db.get(Article, notification.article_id) if notification.article_id else None
    payload: dict[str, Any] = {
        "notification_id": int(notification.id),
        "subscription_id": int(subscription.id),
        "target_type": subscription.target_type,
        "channel": notification.channel,
        "created_at": notification.created_at.isoformat() if notification.created_at else None,
    }
    if article is not None:
        payload["article"] = {
            "id": int(article.id),
            "title": article.title,
            "url": article.url,
            "summary": article.summary_zh or article.summary,
            "category": article.category,
            "final_score": float(article.final_score) if article.final_score is not None else None,
        }
        payload["event_id"] = int(article.event_id) if article.event_id else None
    elif notification.event_id:
        event = db.get(Event, notification.event_id)
        payload["event"] = {"id": int(event.id), "title": event.title} if event else None
    return payload


def webhook_signature(secret: str, body: bytes) -> str:
    """Webhook HMAC-SHA256 签名，头格式 `sha256=<hex>`；未配置密钥时返回空串。"""
    if not secret:
        return ""
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def _send_email(settings: Settings, payload: dict[str, Any], user: User) -> None:
    if not settings.smtp_host or not settings.smtp_from:
        raise RuntimeError("SMTP 未配置（SMTP_HOST / SMTP_FROM）")
    article = payload.get("article") or {}
    message = EmailMessage()
    message["Subject"] = f"[AI Radar] {article.get('title') or '订阅更新'}"
    message["From"] = settings.smtp_from
    message["To"] = user.email
    body = (
        f"{article.get('title')}\n\n{article.get('summary') or ''}\n\n"
        f"评分：{article.get('final_score')}\n链接：{article.get('url')}\n"
    )
    message.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls()
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(message)


def deliver_pending(
    db: Session,
    settings: Settings | None = None,
    *,
    client: httpx.Client | None = None,
    limit: int = 50,
    sleep: Any = time.sleep,
) -> dict[str, Any]:
    """投递 pending 通知：in_app 直接标 sent；email/webhook 失败按次重试并记录错误。"""
    settings = settings or get_settings()
    notifications = db.scalars(
        select(Notification).where(Notification.status.in_(("pending", "failed"))).order_by(Notification.id).limit(max(1, limit))
    ).all()
    counts = {"scanned": len(notifications), "sent": 0, "failed": 0, "skipped": 0}
    own_client = client is None
    http = client or httpx.Client(timeout=10.0)
    try:
        for notification in notifications:
            if int(notification.attempt_count or 0) >= settings.notification_max_attempts:
                counts["skipped"] += 1
                continue
            subscription = db.get(Subscription, notification.subscription_id)
            if subscription is None or not subscription.active:
                counts["skipped"] += 1
                continue
            user = db.get(User, subscription.user_id)
            payload = _payload(db, notification, subscription)
            notification.status = "sending"
            notification.attempt_count = int(notification.attempt_count or 0) + 1
            try:
                if notification.channel == "in_app":
                    notification.status = "sent"
                    notification.sent_at = datetime.now(UTC)
                elif notification.channel == "email":
                    if user is None:
                        raise RuntimeError("订阅用户不存在")
                    _send_email(settings, payload, user)
                    notification.status = "sent"
                    notification.sent_at = datetime.now(UTC)
                elif notification.channel == "webhook":
                    if not settings.webhook_url:
                        raise RuntimeError("WEBHOOK_URL 未配置")
                    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                    headers = {"Content-Type": "application/json", "User-Agent": settings.user_agent}
                    signature = webhook_signature(settings.webhook_signing_secret, body)
                    if signature:
                        headers["X-AI-Radar-Signature"] = signature
                    response = http.post(settings.webhook_url, content=body, headers=headers)
                    if response.status_code >= 300:
                        raise RuntimeError(f"Webhook HTTP {response.status_code}")
                    notification.status = "sent"
                    notification.sent_at = datetime.now(UTC)
                else:
                    raise RuntimeError(f"未知通道 {notification.channel}")
                notification.error = None
                counts["sent"] += 1
            except Exception as exc:  # noqa: BLE001
                notification.status = "failed"
                notification.error = f"{type(exc).__name__}: {exc}"[:500]
                counts["failed"] += 1
                logger.warning("通知 %s 投递失败：%s", notification.id, notification.error)
                if int(notification.attempt_count or 0) < settings.notification_max_attempts:
                    sleep(settings.notification_retry_backoff_seconds)
        db.commit()
    finally:
        if own_client:
            http.close()
    return counts


def list_unread(db: Session, *, limit: int = 50) -> list[Notification]:
    return list(
        db.scalars(
            select(Notification)
            .where(Notification.read_at.is_(None))
            .order_by(Notification.id.desc())
            .limit(max(1, limit))
        ).all()
    )


def notification_payload(db: Session, notification: Notification) -> dict[str, Any]:
    subscription = db.get(Subscription, notification.subscription_id)
    payload = _payload(db, notification, subscription) if subscription is not None else {}
    article = db.get(Article, notification.article_id) if notification.article_id else None
    source = db.get(Source, article.source_id) if article is not None else None
    if article is not None:
        payload["source_name"] = source.name if source is not None else None
    payload.update(
        {
            "id": int(notification.id),
            "status": notification.status,
            "attempt_count": int(notification.attempt_count or 0),
            "error": notification.error,
            "read_at": notification.read_at.isoformat() if notification.read_at else None,
            "created_at": notification.created_at.isoformat() if notification.created_at else None,
        }
    )
    return payload


def mark_read(
    db: Session, notification_ids: list[int] | None = None, *, user_id: int | None = None
) -> int:
    """标记通知已读；传入 user_id 时只操作该用户订阅产生的通知（RBAC 数据隔离）。"""
    stmt = select(Notification).where(Notification.read_at.is_(None))
    if user_id is not None:
        stmt = stmt.join(Subscription, Subscription.id == Notification.subscription_id).where(
            Subscription.user_id == user_id
        )
    if notification_ids:
        stmt = stmt.where(Notification.id.in_(notification_ids))
    rows = db.scalars(stmt).all()
    now = datetime.now(UTC)
    for notification in rows:
        notification.read_at = now
    db.commit()
    return len(rows)
