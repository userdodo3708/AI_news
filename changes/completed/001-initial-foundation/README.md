# 001 初始工程地基（initial-foundation）

- 状态：✅ 已完成
- 日期：2026-12-14
- 关联：`plans/archive/phase-00-foundation.md`、`docs/requirements/v1.0.md`、`docs/changes/`（无独立篇，见架构/数据库/部署文档）

## Proposal

完成阶段 0：确认评审事项、schema 增补、工程骨架、模型/Embedding 连通性、15 信源健康检查与种子、CI 与 Compose、前端脚手架。

## Design

- 单仓库 monorepo：`backend/`（FastAPI + SQLAlchemy + Alembic + Celery）、`frontend/`（Next.js App Router）、`deploy/`（Compose/Dockerfile）。
- 数据层：`schema.sql` 27 表 + S1~S10；Alembic `0001_baseline` 执行 `schema.sql`。
- 配置：pydantic-settings 从环境变量读取，`.env.example` 为模板。
- 信源：`seed_sources.py` + `source_healthcheck.py`，按健康报告启用。

## Tasks

| 任务 | 状态 |
|---|---|
| 评审 Q1~Q18 记录、S1~S10 合入 schema | ✅ |
| Alembic 基线、ORM 模型、`init_db.py` | ✅ |
| Docker Compose（postgres/redis/minio/api/worker/beat）与 Dockerfile | ✅ |
| 15 信源健康检查与种子 | ✅ |
| LLM/Embedding 冒烟脚本 | ✅ |
| Next.js 脚手架与 CI 配置 | ✅ |

## Test Plan / 结果

- `pytest -q -m "not db"` 初始通过；`test_models_schema.py` 校验 ORM 与 schema 一致。
- `scripts/source_healthcheck.py`：14 ok / 1 degraded（机器之心）/ 0 blocked / 0 broken。
- `scripts/smoke_llm.py`：LLM 3/3 + Embedding dim=1024。
- 前端 `tsc` + `next build` 通过；compose config 通过。

## 遗留

- 前端容器镜像本地构建受网络限制未完成（已记录于 `plans/archive/progress-2026-12-17.md`）。
