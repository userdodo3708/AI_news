"""订阅与通知接口（DEVELOPMENT_PLAN §7.5，三期）。

认证与归属（NFR-SEC-01 / §9）：
- 所有订阅/通知接口需要登录（admin/editor/viewer 均可管理自己的订阅与通知）；
- 非 admin 只能看到并操作自己的订阅与通知，admin 可查看与管理全部；
- 触发匹配/投递（`/subscriptions/run`）属于后台任务触发，要求 admin/editor。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import require_editor, require_viewer
from app.db.models import Article, Entity, Notification, Source, Subscription, Topic, User
from app.db.session import get_db
from app.services.subscriptions import (
    SubscriptionError,
    deliver_pending,
    match_and_notify,
    notification_payload,
    validate_subscription_payload,
)
from app.services.subscriptions import mark_read as mark_notifications_read

router = APIRouter(tags=["subscriptions"])


def _is_admin(user: User) -> bool:
    return user.role == "admin"


def _check_owner(user: User, subscription: Subscription) -> None:
    if not _is_admin(user) and int(subscription.user_id) != int(user.id):
        raise HTTPException(status_code=403, detail="无权操作他人的订阅")


def _serialize(db: Session, subscription: Subscription) -> dict[str, Any]:
    target_name = None
    if subscription.topic_id:
        topic = db.get(Topic, subscription.topic_id)
        target_name = topic.name if topic else None
    elif subscription.entity_id:
        entity = db.get(Entity, subscription.entity_id)
        target_name = entity.canonical_name if entity else None
    elif subscription.source_id:
        source = db.get(Source, subscription.source_id)
        target_name = source.name if source else None
    elif subscription.keyword_query:
        target_name = subscription.keyword_query
    return {
        "id": int(subscription.id),
        "user_id": int(subscription.user_id),
        "target_type": subscription.target_type,
        "topic_id": subscription.topic_id,
        "entity_id": subscription.entity_id,
        "source_id": subscription.source_id,
        "keyword_query": subscription.keyword_query,
        "target_name": target_name,
        "min_score": float(subscription.min_score or 0),
        "channel": subscription.channel,
        "frequency": subscription.frequency,
        "active": bool(subscription.active),
        "created_at": subscription.created_at.isoformat() if subscription.created_at else None,
    }


@router.get("/subscriptions")
def list_subscriptions(
    active: bool | None = None,
    limit: int = 50,
    user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(Subscription).order_by(Subscription.id.desc())
    if not _is_admin(user):
        stmt = stmt.where(Subscription.user_id == int(user.id))
    if active is not None:
        stmt = stmt.where(Subscription.active.is_(active))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.limit(max(1, min(limit, 200)))).all()
    return {"total": int(total), "items": [_serialize(db, row) for row in rows]}


@router.post("/subscriptions")
def create_subscription(
    payload: dict[str, Any],
    user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        data = validate_subscription_payload(payload)
    except SubscriptionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    subscription = Subscription(user_id=int(user.id), active=bool(payload.get("active", True)), **data)
    db.add(subscription)
    db.commit()
    db.refresh(subscription)
    return _serialize(db, subscription)


@router.patch("/subscriptions/{subscription_id}")
def update_subscription(
    subscription_id: int,
    payload: dict[str, Any],
    user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    subscription = db.get(Subscription, subscription_id)
    if subscription is None:
        raise HTTPException(status_code=404, detail="订阅不存在")
    _check_owner(user, subscription)
    if "min_score" in payload:
        value = float(payload["min_score"])
        if value < 0 or value > 100:
            raise HTTPException(status_code=400, detail="min_score 需在 0~100")
        subscription.min_score = value
    if "channel" in payload:
        if payload["channel"] not in ("in_app", "email", "webhook"):
            raise HTTPException(status_code=400, detail="channel 不合法")
        subscription.channel = payload["channel"]
    if "frequency" in payload:
        if payload["frequency"] not in ("realtime", "daily", "weekly"):
            raise HTTPException(status_code=400, detail="frequency 不合法")
        subscription.frequency = payload["frequency"]
    if "active" in payload:
        subscription.active = bool(payload["active"])
    db.commit()
    db.refresh(subscription)
    return _serialize(db, subscription)


@router.delete("/subscriptions/{subscription_id}")
def delete_subscription(
    subscription_id: int,
    user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    subscription = db.get(Subscription, subscription_id)
    if subscription is None:
        raise HTTPException(status_code=404, detail="订阅不存在")
    _check_owner(user, subscription)
    db.delete(subscription)
    db.commit()
    return {"deleted": subscription_id}


@router.post("/subscriptions/run")
def run_subscriptions(
    user: User = Depends(require_editor),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """手动触发一轮匹配 + 投递（便于联调与验收，admin/editor）。"""
    from app.workers.tasks.knowledge import enqueue_targeted_reconcile

    matched = match_and_notify(db, settings, reconcile_trigger=enqueue_targeted_reconcile)
    delivered = deliver_pending(db, settings, sleep=lambda _seconds: None)
    return {"match": matched, "deliver": delivered}


@router.get("/notifications")
def list_notifications(
    unread_only: bool = False,
    status: str | None = None,
    limit: int = 50,
    user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = (
        select(Notification)
        .join(Subscription, Subscription.id == Notification.subscription_id)
        .order_by(Notification.id.desc())
    )
    if not _is_admin(user):
        stmt = stmt.where(Subscription.user_id == int(user.id))
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    if status:
        stmt = stmt.where(Notification.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.limit(max(1, min(limit, 200)))).all()
    items = []
    for row in rows:
        payload = notification_payload(db, row)
        if row.article_id:
            article = db.get(Article, row.article_id)
            if article is not None:
                payload["article_title"] = article.title
                payload["article_url"] = article.url
        items.append(payload)
    return {"total": int(total), "unread": sum(1 for row in rows if row.read_at is None), "items": items}


@router.post("/notifications/read")
def read_notifications(
    payload: dict[str, Any] | None = None,
    user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ids = (payload or {}).get("ids")
    if ids is not None and not isinstance(ids, list):
        raise HTTPException(status_code=400, detail="ids 需为数组")
    updated = mark_notifications_read(
        db,
        [int(item) for item in ids] if ids else None,
        user_id=None if _is_admin(user) else int(user.id),
    )
    return {"updated": updated}
