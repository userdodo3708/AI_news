# 阶段 0：前置确认与工程地基（已归档）

- 状态：✅ 已完成（2026-12-14；前端容器构建未实测）
- 对应版本需求：[v1.0.md](../../docs/requirements/v1.0.md)
- 原始依据：[implementation-plan-v1.5.md](implementation-plan-v1.5.md) §1.1

## 目标与交付

| 任务 | 产出 | 结果 |
|---|---|---|
| 人工评审 Q1~Q18 并记录决议 | `docs/decisions/review-decisions.md` | ✅ 全部按建议默认值执行；Q19（埋点规范）全部采纳；Q20 GitHub Releases 改 GitHub API |
| schema 增补 S1~S10 合入 | `schema.sql`、`backend/alembic/versions/0001_baseline.py` | ✅ 27 表、5 个 `vector(1024)`、3 个 HNSW；`upgrade head` 与 `schema.sql` 一致 |
| 仓库骨架、Compose、CI、配置模板 | `backend/`、`frontend/`、`deploy/`、`.env.example`、`.github/workflows/ci.yml` | ✅ 后端服务运行；CI 后续实跑通过 |
| LLM/Embedding 连通性 | `scripts/smoke_llm.py` | ✅ 三档 LLM + Embedding 1024 维；后切换本地 ONNX bge-m3 |
| 信源健康检查与种子 | `scripts/source_healthcheck.py`、`seed_sources.py`、`docs/source-health-report.json` | ✅ 15 源 14 ok / 1 degraded，全部启用 |
| Next.js 前端脚手架 | `frontend/` | ✅ `tsc` + `next build` 通过 |

## 完成证据

- 迁移基线与主库 stamp；Docker postgres/redis/minio healthy；api/worker/beat 运行。
- 冒烟 4/4；文档记录于 `plans/archive/progress-2026-12-17.md` §2。

## 遗留

- 前端 Docker 镜像本地拉取基础镜像受网络限制未构建（NFR-DEP-01 🟡）。
