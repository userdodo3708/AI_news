# 009 快照保留期清理 — Tasks

| # | 任务 | 状态 |
|---|---|---|
| 1 | `app/core/storage.py` 新增 `delete_snapshot`（含 NoSuchKey 幂等、未配置/异常返回失败） | ✅ |
| 2 | 新增 `app/services/maintenance.py::cleanup_snapshots`（dry-run / 审计 / 失败保留路径） | ✅ |
| 3 | 新增 `app/workers/tasks/maintenance.py::cleanup_snapshots_task`；`celery_app` include 路由与 Beat 04:00 | ✅ |
| 4 | 新增 `backend/scripts/cleanup_snapshots.py` CLI（dry-run/limit/json/retention-days） | ✅ |
| 5 | 单元测试 `tests/unit/test_snapshot_cleanup.py`（删除语义 + 服务 dry-run/失败/审计） | ✅ |
| 6 | 集成测试 `tests/integration/test_maintenance_db.py`（DB 选择/保留期/dry-run/幂等） | ✅ |
| 7 | 文档：async-tasks/README/部署手册/backlog/requirements 状态/变更记录/CHANGELOG | ✅ |
| 8 | 回归：ruff + 单元 + DB 集成 + 前端构建（按回归清单） | ✅ |
| 9 | 完成后移入 `changes/completed/009-snapshot-retention-cleanup/` 并更新索引 | ✅ |

## 风险与依赖

- 集成测试使用注入的 fake S3 client，不依赖真实 MinIO/网络。
- 生产对象存储未配置时任务应返回失败计数而非抛出异常中断 Beat。
