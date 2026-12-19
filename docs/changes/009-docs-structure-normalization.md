# 009 文档结构规范化（docs / plans / changes 分层治理）

- 关联：`/changes/completed/008-docs-structure-normalization/`；ADR-013；NFR-GOV-01
- 时间：2026-12-19

## 背景与目标

原文档集中在根目录 `DEVELOPMENT_PLAN.md` 与 `docs/` 扁平目录，计划、进度、技术债、决策、需求追踪与变更分析职责混杂。需要按「需求 / 架构 / 接口 / 数据库 / 开发 / 测试 / 决策 / 变更」重新组织，并明确 `/plans`（开发计划）与 `/changes`（增量变更过程）的独立位置，把约束边界沉淀到根 `AGENTS.md`、`CLAUDE.md`，把结构规范沉淀到 `README.md`。

## 技术方案（纯文档，不改运行代码）

1. **docs/ 新目录**：requirements（overview + v1.0/v2.0/v3.0 + features + traceability-matrix）、architecture（overview/system/backend/frontend/project-structure/module-design/*）、api（overview + interfaces/*）、database（overview/schema/migrations）、development（coding/git/testing/agent/deployment）、testing（test-strategy/regression/test-cases/*）、decisions（ADR-001~013 + review-decisions）、changes（001~009）。
2. **旧文档迁移**：`docs/PROGRESS.md` → `plans/archive/progress-2026-12-17.md`；`docs/IMPLEMENTATION-PLAN.md` → `plans/archive/implementation-plan-v1.5.md`；`docs/TECHNICAL-DEBT.md` → `plans/backlog.md`；`docs/COMPLETION-REPORT.md` → `plans/archive/completion-report-2026-12-17.md`；`DEVELOPMENT_PLAN.md` → `plans/archive/development-plan-v0.5.md`；`docs/REQUIREMENT_TRACEABILITY_MATRIX.md` → `docs/requirements/traceability-matrix.md`；`docs/review-decisions.md` → `docs/decisions/review-decisions.md`；`docs/DEPLOYMENT.md` → `docs/development/deployment.md`；`docs/langfuse-trace-points.md` → `docs/architecture/module-design/observability-trace-points.md`。原路径保留跳转说明，避免破坏历史引用；脚本依赖的 `docs/source-health-report*.json` 保留原位。
3. **plans/**：roadmap.md、current-phase.md、backlog.md、active/phase-04-release-readiness.md、archive/phase-00~03 与基线条目。
4. **changes/**：README、active/008-docs-structure-normalization/{proposal,design,tasks,test-plan}.md、completed/001~007 记录、archive/README。
5. **根文件**：重写 `AGENTS.md` / `CLAUDE.md`（同步）纳入开发约束边界；`README.md` 更新项目目录与文档体系；新增 `CHANGELOG.md`。
6. **代码位置映射**：`tests/`→`backend/tests/`，`scripts/`→`backend/scripts/`；不迁移代码、不改导入路径、不影响 CI。

## 影响分析

- 运行代码、数据库、API、Celery、配置：无影响。
- 引用路径：仓库内文档交叉引用更新为新路径；旧路径保留跳转；外部脚本引用的 JSON 路径不变。
- 维护规则：后续改动必须遵循 `docs/development/git-workflow.md` 的文档联动表。

## 验证证据

- 目录树与 README 的「项目目录 / 文档体系」一致；
- 旧路径跳转文件存在，新文件链接逐项检查；
- `git status` 仅包含文档新增/移动/修改；未触及 backend/frontend/deploy/schema.sql/CI。

## 遗留

- 旧文档中部分历史状态引用（如当时测试数 248/269）保留原貌，不代表当前基线；当前基线以 `plans/current-phase.md` 与 `docs/requirements/traceability-matrix.md` 为准。
