# 008 文档结构规范化 — Proposal

- 状态：✅ 已完成（2026-12-19）
- 日期：2026-12-19
- 关联：ADR-013、NFR-GOV-01、`docs/changes/009-docs-structure-normalization.md`

## 背景与问题

项目文档散落在根目录与 `docs/` 扁平目录：

- `DEVELOPMENT_PLAN.md`（925 行）、`docs/IMPLEMENTATION-PLAN.md`、`docs/PROGRESS.md`、`docs/TECHNICAL-DEBT.md`、`docs/COMPLETION-REPORT.md` 混有计划、进度、风险、评审；
- 缺少统一的架构文档（模块设计、后端/前端架构、目录规范）、API 按领域拆分、数据库表字典与迁移规范；
- 没有独立的「开发计划」与「增量变更」目录，也没有版本需求（v1.0/v2.0/v3.0）、ADR、测试策略/回归清单的固定位置；
- 开发约束边界分散在 `AGENTS.md`/`CLAUDE.md` 的上游需求描述中，缺少对文档同步、禁止事项、变更流程的明确边界。

## 目标

1. 按如下结构规范重新组织文档：`docs/{requirements,architecture,api,database,development,testing,decisions,changes}`、`plans/`、`changes/`。
2. 将既有文档迁移到新位置并保留旧路径跳转，内容不丢失；按代码与最新提交反向解读生成缺失文档（需求版本、功能拆分、架构/模块设计、API、数据库、开发规范、测试策略/回归/用例、ADR、变更记录）。
3. 在根 `README.md` 沉淀结构规范与文档导航；在 `AGENTS.md` 与 `CLAUDE.md` 同步写入开发约束边界；新增 `CHANGELOG.md`。

## 范围

- 范围内：所有 markdown 文档与目录结构调整、旧路径跳转、索引/链接修正、根文档更新。
- 范围外：不修改 `backend/`、`frontend/`、`deploy/`、`schema.sql`、`.github/`；不迁移测试/脚本代码；不改动运行行为。

## 验收标准

- 目标目录树完整存在，每个文档非空且指向真实模块/文件/命令。
- 旧路径（`DEVELOPMENT_PLAN.md`、`docs/PROGRESS.md` 等）保留跳转说明，不丢历史。
- `README.md` 包含新的项目结构与文档体系说明；`AGENTS.md` 与 `CLAUDE.md` 内容一致并包含开发约束边界。
- 所有新增/移动不影响 CI（仅文档变更）。
- 已知状态基线准确（321 passed、76/18/1、CI run `50065857290`）。
