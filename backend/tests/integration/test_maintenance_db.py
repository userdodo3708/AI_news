"""维护任务 DB 集成测试（TD-D11）：快照保留期清理。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete

from app.core.config import Settings
from app.db.models import RawDocument, Source
from app.db.session import SessionLocal
from app.pipeline.url import url_hash
from app.services.maintenance import cleanup_snapshots

pytestmark = pytest.mark.db


class FakeS3:
    def __init__(self, *, fail_keys: set[str] | None = None):
        self.fail_keys = fail_keys or set()
        self.deleted: list[tuple[str, str]] = []

    def delete_object(self, Bucket: str, Key: str) -> dict:
        if Key in self.fail_keys:
            raise RuntimeError("s3 unavailable")
        self.deleted.append((Bucket, Key))
        return {}


def _settings(**overrides) -> Settings:
    base = {"_env_file": None, "s3_snapshot_retention_days": 180, "s3_bucket": "ai-radar-snapshots"}
    base.update(overrides)
    return Settings(**base)


@pytest.fixture
def snapshot_env():
    key = f"snap{uuid.uuid4().hex[:8]}"
    now = datetime.now(UTC)
    with SessionLocal() as db:
        source = Source(
            name=f"Snapshot Source {key}",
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

        old_url = f"https://{key}.example.com/old"
        new_url = f"https://{key}.example.com/new"
        old_doc = RawDocument(
            source_id=source.id,
            url=old_url,
            canonical_url=old_url,
            url_hash=url_hash(old_url),
            title=f"旧文档 {key}",
            fetched_at=now - timedelta(days=200),
            http_status=200,
            snapshot_path=f"s3://ai-radar-snapshots/raw/{key}/old.txt",
            raw_meta={"author": "old"},
        )
        new_doc = RawDocument(
            source_id=source.id,
            url=new_url,
            canonical_url=new_url,
            url_hash=url_hash(new_url),
            title=f"新文档 {key}",
            fetched_at=now - timedelta(days=10),
            http_status=200,
            snapshot_path=f"s3://ai-radar-snapshots/raw/{key}/new.txt",
            raw_meta={"author": "new"},
        )
        db.add_all([old_doc, new_doc])
        db.commit()
        ids = {
            "key": key,
            "old_id": int(old_doc.id),
            "new_id": int(new_doc.id),
            "old_key": f"raw/{key}/old.txt",
            "new_key": f"raw/{key}/new.txt",
            "old_path": f"s3://ai-radar-snapshots/raw/{key}/old.txt",
            "new_path": f"s3://ai-radar-snapshots/raw/{key}/new.txt",
            "source_id": int(source.id),
        }
    yield ids
    with SessionLocal() as db:
        db.execute(delete(RawDocument).where(RawDocument.source_id == ids["source_id"]))
        db.execute(delete(Source).where(Source.id == ids["source_id"]))
        db.commit()


def test_cleanup_snapshots_respects_retention_and_is_idempotent(snapshot_env):
    settings = _settings()
    client = FakeS3()
    with SessionLocal() as db:
        dry = cleanup_snapshots(db, settings, dry_run=True, client=client)
        dry_ids = {item["raw_document_id"] for item in dry["items"]}
        assert snapshot_env["old_id"] in dry_ids
        assert snapshot_env["new_id"] not in dry_ids
        assert client.deleted == []
        old = db.get(RawDocument, snapshot_env["old_id"])
        assert old.snapshot_path == snapshot_env["old_path"]

        first = cleanup_snapshots(db, settings, client=client)
        assert first["failed"] == 0
        assert ("ai-radar-snapshots", snapshot_env["old_key"]) in client.deleted
        assert ("ai-radar-snapshots", snapshot_env["new_key"]) not in client.deleted

        db.expire_all()
        old = db.get(RawDocument, snapshot_env["old_id"])
        new = db.get(RawDocument, snapshot_env["new_id"])
        assert old.snapshot_path is None
        audit = (old.raw_meta or {}).get("snapshot_cleanup") or {}
        assert audit.get("reason") == "retention"
        assert audit.get("key") == snapshot_env["old_path"]
        assert audit.get("retention_days") == 180
        assert new.snapshot_path == snapshot_env["new_path"]

        second = cleanup_snapshots(db, settings, client=client)
        second_keys = {item["raw_document_id"] for item in second["items"]}
        assert snapshot_env["old_id"] not in second_keys
        assert second["deleted"] == 0


def test_cleanup_failure_keeps_path_for_retry(snapshot_env):
    client = FakeS3(fail_keys={snapshot_env["old_key"]})
    with SessionLocal() as db:
        result = cleanup_snapshots(db, _settings(), client=client)
        assert result["failed"] >= 1
        assert any(item["raw_document_id"] == snapshot_env["old_id"] for item in result["failures"])
        db.expire_all()
        old = db.get(RawDocument, snapshot_env["old_id"])
        assert old.snapshot_path == snapshot_env["old_path"]
        assert "snapshot_cleanup" not in (old.raw_meta or {})

        # 重试成功后清空路径
        retry_client = FakeS3()
        retried = cleanup_snapshots(db, _settings(), client=retry_client)
        assert retried["deleted"] >= 1
        db.expire_all()
        old = db.get(RawDocument, snapshot_env["old_id"])
        assert old.snapshot_path is None
