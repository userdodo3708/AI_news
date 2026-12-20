"""快照保留期清理单测（TD-D11）：对象删除语义与清理服务（无网络/无数据库）。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.core.config import Settings
from app.core.storage import delete_snapshot
from app.services.maintenance import cleanup_snapshots


def _settings(**overrides) -> Settings:
    base = {
        "_env_file": None,
        "s3_endpoint_url": "http://minio:9000",
        "s3_bucket": "ai-radar-snapshots",
        "s3_snapshot_retention_days": 180,
    }
    base.update(overrides)
    return Settings(**base)


class FakeS3:
    def __init__(self, *, fail_keys: set[str] | None = None, missing_keys: set[str] | None = None):
        self.fail_keys = fail_keys or set()
        self.missing_keys = missing_keys or set()
        self.deleted: list[tuple[str, str]] = []

    def delete_object(self, Bucket: str, Key: str) -> dict:
        if Key in self.missing_keys:
            exc = RuntimeError("missing")
            exc.response = {"Error": {"Code": "NoSuchKey"}}  # type: ignore[attr-defined]
            raise exc
        if Key in self.fail_keys:
            raise RuntimeError("s3 down")
        self.deleted.append((Bucket, Key))
        return {}


class _Result:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self, docs):
        self.docs = docs
        self.commits = 0

    def scalars(self, _stmt):
        return _Result(self.docs)

    def commit(self):
        self.commits += 1


def test_delete_snapshot_success_missing_and_failures():
    settings = _settings()
    client = FakeS3()
    assert delete_snapshot(settings, "s3://bucket/raw/1/a.txt", client=client) == (True, None)
    assert client.deleted == [("bucket", "raw/1/a.txt")]

    # 对象不存在视为已删除（幂等成功）
    missing = FakeS3(missing_keys={"gone.txt"})
    assert delete_snapshot(settings, "s3://bucket/gone.txt", client=missing) == (True, None)

    failing = FakeS3(fail_keys={"bad.txt"})
    ok, error = delete_snapshot(settings, "s3://bucket/bad.txt", client=failing)
    assert ok is False and "s3 down" in (error or "")

    assert delete_snapshot(settings, "http://not-s3/a.txt", client=client)[0] is False
    assert delete_snapshot(settings, "s3://bucket", client=client)[0] is False
    assert delete_snapshot(_settings(s3_endpoint_url=None), "s3://bucket/a.txt")[0] is False


def test_cleanup_dry_run_lists_candidates_without_deleting_or_writing():
    now = datetime(2026, 12, 20, tzinfo=UTC)
    old = SimpleNamespace(
        id=1,
        snapshot_path="s3://bucket/old.txt",
        fetched_at=now - timedelta(days=200),
        raw_meta={},
    )
    client = FakeS3()
    db = FakeSession([old])
    result = cleanup_snapshots(db, _settings(), now=now, dry_run=True, client=client)
    assert result["dry_run"] is True
    assert result["candidates"] == 1 and result["deleted"] == 0
    assert result["items"][0]["raw_document_id"] == 1
    assert client.deleted == []
    assert old.snapshot_path == "s3://bucket/old.txt"
    assert db.commits == 0


def test_cleanup_deletes_and_audits_raw_meta():
    now = datetime(2026, 12, 20, tzinfo=UTC)
    old = SimpleNamespace(
        id=7,
        snapshot_path="s3://bucket/raw/old.txt",
        fetched_at=now - timedelta(days=181),
        raw_meta={"author": "a"},
    )
    client = FakeS3()
    db = FakeSession([old])
    result = cleanup_snapshots(db, _settings(), now=now, client=client)
    assert result["deleted"] == 1 and result["failed"] == 0
    assert client.deleted == [("bucket", "raw/old.txt")]
    assert old.snapshot_path is None
    assert old.raw_meta["author"] == "a"
    audit = old.raw_meta["snapshot_cleanup"]
    assert audit["reason"] == "retention"
    assert audit["key"] == "s3://bucket/raw/old.txt"
    assert audit["retention_days"] == 180
    assert audit["deleted_at"] == now.isoformat()
    assert db.commits == 1


def test_cleanup_failure_keeps_snapshot_path_for_retry():
    now = datetime(2026, 12, 20, tzinfo=UTC)
    old = SimpleNamespace(
        id=9,
        snapshot_path="s3://bucket/raw/fail.txt",
        fetched_at=now - timedelta(days=200),
        raw_meta={},
    )
    client = FakeS3(fail_keys={"raw/fail.txt"})
    result = cleanup_snapshots(FakeSession([old]), _settings(), now=now, client=client)
    assert result["deleted"] == 0 and result["failed"] == 1
    assert result["failures"][0]["raw_document_id"] == 9
    assert old.snapshot_path == "s3://bucket/raw/fail.txt"
    assert "snapshot_cleanup" not in (old.raw_meta or {})
