# 009 快照保留期清理 — Design

## 1. 方案

- `app/core/storage.py` 新增 `delete_snapshot(settings, snapshot_path, *, client=None) -> tuple[bool, str | None]`：
  - 解析 `s3://bucket/key`；
  - 未配置对象存储且未注入客户端时返回失败（不抛出）；
  - 调用 `delete_object(Bucket, Key)`；对象不存在（`NoSuchKey` / `404`）视为成功（已删除/幂等）；其他异常返回失败原因。
- 新增 `app/services/maintenance.py`：
  - `cleanup_snapshots(db, settings=None, *, now=None, dry_run=False, limit=500, client=None)`：
    1. `cutoff = now - timedelta(days=s3_snapshot_retention_days)`；
    2. 查询 `RawDocument.snapshot_path IS NOT NULL AND fetched_at < cutoff`，按 `fetched_at, id` 升序限制 `limit`；
    3. `dry_run=True`：仅返回候选（id、snapshot_path、fetched_at），不调用对象存储、不写库；
    4. 逐条调用 `delete_snapshot`；成功则 `snapshot_path=None`，`raw_meta = {**raw_meta, "snapshot_cleanup": {"deleted_at": ..., "reason": "retention", "key": ..., "retention_days": ...}}`；失败记录到 `failures` 且保留原路径；
    5. 统一 `db.commit()`；返回 `retention_days/cutoff/dry_run/candidates/deleted/failed/items/failures`。
- 新增 Celery 任务 `app/workers/tasks/maintenance.py`：
  - `cleanup_snapshots_task(dry_run=False, limit=500)`，路由 `app.workers.tasks.maintenance.*`（既有 `maintenance` 队列，由 `worker-collect` 消费）；
  - Beat 新增 `cleanup-snapshots`，每日 04:00（`Asia/Shanghai`），在知识复核（03:00）之后、日报（07:30）之前。
- 新增脚本 `backend/scripts/cleanup_snapshots.py`：支持 `--dry-run`、`--limit`、`--retention-days`（覆盖环境变量）、`--database-url`、`--json`，便于运维手动执行与演练。

## 2. 影响分析

| 维度 | 影响 |
|---|---|
| 数据库 | 无 schema 变更；更新 `raw_documents.snapshot_path` 与 `raw_meta.snapshot_cleanup` |
| API | 无新增接口 |
| Celery/Beat | 新增 `app.workers.tasks.maintenance` 模块（加入 `include`）与 1 项 Beat 调度（12→13 项） |
| 配置 | 复用 `S3_SNAPSHOT_RETENTION_DAYS`（默认 180）；无新配置项 |
| 存储 | 仅删除超过保留期的内部快照对象；失败保留并下次重试 |
| 安全/合规 | 符合 Q16「仅内部使用、保留 180 天」；不记录正文内容 |
| 性能 | 单次默认最多 500 条，按 `fetched_at` 索引范围查询；对象删除逐条进行 |

## 3. 兼容/回滚

- 纯新增能力；无迁移。回滚可停用 Beat 项/删除任务代码；已清理的快照不可恢复（内部可重采集，符合可接受边界）。
- 删除失败不会丢数据库路径；对象不存在按成功处理，保证幂等。
