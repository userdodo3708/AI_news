# 008 文档结构规范化 — Design

## 1. 方案

### 1.1 目录分层

- **docs/**：稳定技术知识
  - `requirements/`：`overview.md`、`v1.0.md`、`v2.0.md`、`v3.0.md`、`features/*`、`traceability-matrix.md`
  - `architecture/`：`overview.md`、`system-architecture.md`、`backend.md`、`frontend.md`、`project-structure.md`、`module-design/*`
  - `api/`：`overview.md`、`interfaces/*`（10 个领域）
  - `database/`：`overview.md`、`schema.md`、`migrations.md`
  - `development/`：`coding-standards.md`、`git-workflow.md`、`testing-guide.md`、`agent-development.md`、`deployment.md`
  - `testing/`：`test-strategy.md`、`regression.md`、`test-cases/*`
  - `decisions/`：`README.md`、ADR-001~013、`review-decisions.md`
  - `changes/`：模块/需求改动的技术设计与影响分析（9 篇）
- **plans/**：`roadmap.md`、`current-phase.md`、`backlog.md`、`active/phase-04-release-readiness.md`、`archive/`（阶段 0~3 + 原始基线）
- **changes/**：`active/008-docs-structure-normalization/`、`completed/001~007/`、`archive/`

### 1.2 迁移映射（git mv 保留历史）

| 原路径 | 新路径 |
|---|---|
| `DEVELOPMENT_PLAN.md` | `plans/archive/development-plan-v0.5.md` |
| `docs/IMPLEMENTATION-PLAN.md` | `plans/archive/implementation-plan-v1.5.md` |
| `docs/PROGRESS.md` | `plans/archive/progress-2026-12-17.md` |
| `docs/COMPLETION-REPORT.md` | `plans/archive/completion-report-2026-12-17.md` |
| `docs/TECHNICAL-DEBT.md` | `plans/backlog.md` |
| `docs/REQUIREMENT_TRACEABILITY_MATRIX.md` | `docs/requirements/traceability-matrix.md` |
| `docs/review-decisions.md` | `docs/decisions/review-decisions.md` |
| `docs/DEPLOYMENT.md` | `docs/development/deployment.md` |
| `docs/langfuse-trace-points.md` | `docs/architecture/module-design/observability-trace-points.md` |

保留原位：`docs/source-health-report*.json`（脚本输出/历史命令路径）、`schema.sql`、`sources.md`、`backend/tests`、`backend/scripts`。每个迁移原路径写跳转文件，避免外部引用 404。

### 1.3 反向解读方法

- 以 `backend/app/**`、`frontend/src/**`、`schema.sql`、`celery_app.py`、`.github/workflows/ci.yml`、`tests/**` 为准，对照 `plans/archive/progress-2026-12-17.md` 与 RTM 校验状态与数量，不编造未在代码/文档出现的能力。
- 历史文档中的过期数字保留在原归档文件；新文档统一采用最新基线（2026-12-17：321 passed、76/18/1、CI run `50065857290`）。

### 1.4 根文件

- `README.md`：更新状态头、项目目录（规范结构 + 映射）、文档体系与变更规则、开发规范、文档导航与合规声明。
- `AGENTS.md` / `CLAUDE.md`：同一份内容（开发约束边界 + 项目上游依据摘要 + 文档路由 + 验证命令）。
- `CHANGELOG.md`：版本级记录（v0.5 架构 → v3.0 功能完成/P1 收口 → 2026-12-19 文档结构规范化）。

## 2. 影响分析

| 维度 | 影响 |
|---|---|
| 运行代码/DB/API/Celery/配置 | 无 |
| CI | 无（仅文档变更；CI 不校验文档链接） |
| 历史链接 | 原路径保留跳转，不破坏；仓库内新文档使用新路径 |
| 维护成本 | 新增文档联动规则，后续改动需按 `docs/development/git-workflow.md` 同步 |
| 风险 | 新文档与实际代码不一致 → 以代码/测试为准已逐项核对；链接拼写错误 → 执行链接检查 |

## 3. 回滚方案

纯文档改动，回滚即恢复本次提交；原文件内容均通过 git 历史与归档保留。
