# 009 快照保留期清理（TD-D11）

- 状态：进行中
- 日期：2026-12-20
- 关联：阶段 4 任务 #4（P1）、TD-D11（plans/backlog.md）、NFR-COMP-01 / Q16（快照保留 180 天）

## 背景与问题

`S3_SNAPSHOT_RETENTION_DAYS=180` 目前只有配置，没有清理任务。`raw_documents.snapshot_path` 指向的内部快照（对象存储）会持续增长，既占存储也不符合保留期约定。

## 目标

1. 新增对象存储快照删除能力与按保留期清理的服务/Celery maintenance 任务/手动脚本。
2. 仅清理 `fetched_at` 早于保留期的 `raw_documents` 快照；删除成功后清空 `snapshot_path` 并在 `raw_meta.snapshot_cleanup` 写审计信息（时间、原因、原 key）；删除失败保留路径便于下次重试。
3. 支持 `dry-run` 只列出候选不删除；幂等可重复执行。
4. 不修改 `schema.sql`（复用现有列与 `raw_meta`），不改动采集/分析行为。

## 范围外

- 不清理 `raw_documents` 行本身（审计需要）。
- 不实现 MinIO 生命周期策略自动化（由任务按数据库记录清理）。
