# 010 快照保留期清理（TD-D11）

- 关联：`/changes/completed/009-snapshot-retention-cleanup/`；阶段 4 任务 #4（P1）；NFR-COMP-01、Q16；plans/backlog.md TD-D11（关闭）
- 时间：2026-12-20

## 背景与目标

对象存储中的原文快照原仅靠配置 `S3_SNAPSHOT_RETENTION_DAYS=180` 约定保留期，没有清理任务，MinIO 会持续增长。本次补齐按保留期清理快照的维护任务，并在删除成功后保留审计记录。

## 技术方案

1. `app/core/storage.py::delete_snapshot`：
   - 解析 `s3://bucket/key`，调用 S3 `delete_object`；
   - 对象不存在（`NoSuchKey` / 404 / NotFound）视为成功，保证幂等；
   - 路径非法、未配置对象存储或客户端异常返回 `(False, error)`，不抛出到任务层。
2. `app/services/maintenance.py::cleanup_snapshots`：
   - 查询 `raw_documents.snapshot_path IS NOT NULL` 且 `fetched_at < now - retention_days` 的记录，按 `fetched_at, id` 升序，`limit` 默认 500（上限 5000）；
   - `dry_run=True` 仅返回候选（id、snapshot_path、fetched_at），不访问对象存储、不写库；
   - 删除成功后清空 `snapshot_path`，写 `raw_meta.snapshot_cleanup = {deleted_at, reason:"retention", key, retention_days}`；
   - 删除失败保留原路径，返回 `failures`，下次任务可重试；
   - 不删除 `raw_documents` 行本身（保留审计与引用）。
3. `app/workers/tasks/maintenance.py::cleanup_snapshots_task`：Celery 任务（`maintenance` 队列），`celery_app` include 新增模块；Beat 新增 `cleanup-snapshots` 每日 04:00（时区 `Asia/Shanghai`），Beat 由 12 项增至 13 项。
4. `backend/scripts/cleanup_snapshots.py`：手动/演练 CLI，支持 `--dry-run`、`--limit`、`--retention-days`、`--database-url`、`--json`；存在失败时退出码 1。

## 影响分析

- 数据库：无 schema/迁移变更；仅更新 `raw_documents.snapshot_path` 与 `raw_meta`。
- API：无新增/变更接口。
- Celery/Beat：新增 1 个任务模块与 1 项 Beat 调度；`maintenance` 队列已由 `worker-collect` 消费。
- 配置：复用 `S3_SNAPSHOT_RETENTION_DAYS`（默认 180），无新配置项。
- 存储/合规：删除超过保留期的内部快照对象；不返回/记录正文；失败不丢路径。
- 性能：单次默认最多 500 条，按 `fetched_at` 范围查询；删除逐条执行。

## 验证证据

- 单元 `tests/unit/test_snapshot_cleanup.py`（4 个测试函数）：删除语义（成功/不存在幂等/失败/非法路径/未配置）、dry-run、成功审计、失败保留路径。
- 集成 `tests/integration/test_maintenance_db.py`（2 个测试函数，真实 PostgreSQL + fake S3）：保留期过滤、dry-run 不改库、成功后清空路径与审计、新文档不受影响、重复执行幂等、失败重试。
- 实测：`scripts/cleanup_snapshots.py --dry-run --json --limit 3` 输出 `retention_days=180`、`candidates=0`；Beat `beat_count=13` 且包含 `cleanup-snapshots`（每日 04:00）。
- 全量回归：`ruff` 通过、`pytest` **333 passed**（310 单元 + 23 DB 集成）。

## 遗留

- 仅清理数据库已登记的快照（孤儿对象需依赖 MinIO 生命周期策略，另行评估）。
