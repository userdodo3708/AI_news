# 009 快照保留期清理 — Test Plan

## 单元（`tests/unit/test_snapshot_cleanup.py`）

- `delete_snapshot` 正常删除调用 `delete_object(Bucket, Key)` 并返回 `(True, None)`；
- `s3://` 格式非法、未配置 S3、客户端异常返回 `(False, error)`；
- 客户端抛 `NoSuchKey`/404 视为成功（幂等）；
- `cleanup_snapshots` dry-run 不调用 client、不改库；
- 删除成功清空 `snapshot_path` 并写 `raw_meta.snapshot_cleanup`（deleted_at/reason/key/retention_days）；
- 删除失败保留 `snapshot_path` 并计入 `failures`。

## DB 集成（`tests/integration/test_maintenance_db.py`，`@pytest.mark.db`）

- 构造旧文档（`fetched_at` 早于保留期）与新文档（保留期内）+ fake S3 client；
- dry-run 返回旧文档候选且数据库不变；
- 实际清理只删除旧文档对应 key、清空其 `snapshot_path`、写审计；新文档不受影响；
- 第二次执行（幂等）候选为 0；
- 失败场景（fake client 抛错）保留旧文档 `snapshot_path`，后续可按失败重试。

## 回归清单（docs/testing/regression.md）

- 后端：`ruff check app scripts tests`；`pytest -q -m "not db"`；DB 集成（本地 PG 可用时）。
- 前端未改动，可选执行 typecheck/build。
- 文档同步检查与变更归档。

## 执行记录（2026-12-20）

| 项 | 命令 | 结果 |
|---|---|---|
| ruff | `.venv/Scripts/python.exe -m ruff check app scripts tests` | All checks passed |
| 单元测试 | `.venv/Scripts/python.exe -m pytest -q -m "not db"` | 310 passed, 23 deselected |
| 全量测试（含 DB） | `RUN_DB_TESTS=1 DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" pytest -q` | 333 passed |
| 快照清理 CLI dry-run | `scripts/cleanup_snapshots.py --dry-run --json --limit 3 --database-url ...` | `retention_days=180`、`candidates=0`、`dry_run=true` |
| Beat 调度 | 导入 `celery_app.conf.beat_schedule` | 13 项，含 `cleanup-snapshots`（每日 04:00） |

