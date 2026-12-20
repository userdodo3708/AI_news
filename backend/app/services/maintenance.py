"""数据保留与维护任务（TD-D11）：按保留期清理内部对象存储快照。"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.storage import delete_snapshot
from app.db.models import RawDocument

logger = logging.getLogger(__name__)

SNAPSHOT_CLEANUP_REASON = "retention"


def cleanup_snapshots(
    db: Session,
    settings: Settings | None = None,
    *,
    now: datetime | None = None,
    dry_run: bool = False,
    limit: int = 500,
    client: Any = None,
) -> dict[str, Any]:
    """清理超过 `S3_SNAPSHOT_RETENTION_DAYS` 的 raw_documents 内部快照。

    - 仅处理 `snapshot_path IS NOT NULL` 且 `fetched_at < cutoff` 的记录（按 fetched_at 升序，limit 上限）；
    - 删除成功后清空 `snapshot_path` 并在 `raw_meta.snapshot_cleanup` 写审计信息；
    - 删除失败保留原路径并计入 failures，供下次任务重试；
    - dry_run 只返回候选，不访问对象存储、不写库；
    - 不删除 raw_documents 行（保留审计）。
    """
    settings = settings or get_settings()
    now = now or datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    retention_days = max(1, int(settings.s3_snapshot_retention_days or 180))
    cutoff = now - timedelta(days=retention_days)
    batch_limit = max(1, min(int(limit or 500), 5000))

    docs = list(
        db.scalars(
            select(RawDocument)
            .where(
                RawDocument.snapshot_path.is_not(None),
                RawDocument.fetched_at.is_not(None),
                RawDocument.fetched_at < cutoff,
            )
            .order_by(RawDocument.fetched_at.asc(), RawDocument.id.asc())
            .limit(batch_limit)
        ).all()
    )
    summary: dict[str, Any] = {
        "retention_days": retention_days,
        "cutoff": cutoff.isoformat(),
        "dry_run": bool(dry_run),
        "candidates": len(docs),
        "deleted": 0,
        "failed": 0,
        "items": [],
        "failures": [],
    }
    if dry_run:
        summary["items"] = [
            {
                "raw_document_id": int(doc.id),
                "snapshot_path": doc.snapshot_path,
                "fetched_at": doc.fetched_at.isoformat() if doc.fetched_at else None,
            }
            for doc in docs
        ]
        return summary

    deleted_at = now.isoformat()
    for doc in docs:
        snapshot_path = doc.snapshot_path
        ok, error = delete_snapshot(settings, snapshot_path, client=client)
        if not ok:
            summary["failed"] += 1
            summary["failures"].append(
                {
                    "raw_document_id": int(doc.id),
                    "snapshot_path": snapshot_path,
                    "error": error,
                }
            )
            continue
        meta = dict(doc.raw_meta or {})
        meta["snapshot_cleanup"] = {
            "deleted_at": deleted_at,
            "reason": SNAPSHOT_CLEANUP_REASON,
            "key": snapshot_path,
            "retention_days": retention_days,
        }
        doc.raw_meta = meta
        doc.snapshot_path = None
        summary["deleted"] += 1
        summary["items"].append(
            {
                "raw_document_id": int(doc.id),
                "snapshot_path": snapshot_path,
                "deleted_at": deleted_at,
            }
        )
    db.commit()
    logger.info(
        "快照清理完成：retention_days=%s candidates=%s deleted=%s failed=%s",
        retention_days,
        summary["candidates"],
        summary["deleted"],
        summary["failed"],
    )
    return summary
