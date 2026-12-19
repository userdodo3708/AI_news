# ADR-013：文档分层治理：docs / plans / changes 职责边界

- 状态：Accepted
- 日期：2026-12-19
- 关联：NFR-GOV-01、本次文档结构规范化变更（`changes/completed/008-docs-structure-normalization/`）

## 背景

项目早期文档集中在 `docs/` 根目录（PROGRESS、IMPLEMENTATION-PLAN、TECHNICAL-DEBT、REQUIREMENT_TRACEABILITY_MATRIX 等）与根目录 DEVELOPMENT_PLAN，随着功能扩张出现职责重叠：计划、进度、技术债、变更影响分析与需求追踪混在一起，难以判断「什么变化该写到哪里」以及「哪些是当前有效规范」。

## 决策

采用分层文档治理，职责固定：

| 位置 | 职责 | 更新时机 |
|---|---|---|
| `docs/requirements/` | 版本需求（v1.0/v2.0/v3.0…）、功能需求拆分、追踪矩阵 | 需求内容更迭 |
| `docs/architecture/` | 架构总览、系统/后端/前端架构、目录规范、模块设计 | 架构或模块边界变化 |
| `docs/api/`、`docs/database/` | 接口与数据字典/迁移 | API/schema 变化 |
| `docs/development/` | 编码规范、Git 流程、测试指南、Agent 开发规范、部署运维 | 工程规范变化 |
| `docs/testing/` | 测试策略、回归清单、用例与评估说明 | 每次改造的回归项与测试策略 |
| `docs/decisions/` | ADR + 评审决议 | **仅架构层面改变**才新增/修改 ADR |
| `docs/changes/` | 模块/需求改动的设计、影响分析与验证证据（长期沉淀） | 每次模块级/需求级改造 |
| `plans/` | 长期路线图、当前阶段、进行中计划、归档计划、技术债 backlog | 项目开发计划必须录入 |
| `changes/` | 增量开发与变更过程记录（active/completed/archive，NNN-slug 目录） | 每次增量开发与变更 |
| 根 `AGENTS.md` / `CLAUDE.md` | 开发约束边界（同一份内容保持同步） | 约束变化时 |
| 根 `README.md` | 项目入口 + 结构规范统一说明 | 结构或入口变化时 |
| 根 `CHANGELOG.md` | 版本级变更日志 | 每次版本/重要交付 |

## 理由与取舍

- 过程态（计划/变更跟踪）与知识态（架构/决策/变更影响）分离，避免已完成的过程文档污染规范入口。
- 迁移旧文档时保留原路径跳转说明，不破坏历史引用与脚本路径；`schema.sql`、`sources.md`、`docs/source-health-report*.json`、`backend/tests`、`backend/scripts` 保持原位并记录映射（见 `docs/architecture/project-structure.md`）。
- 文档与代码同仓提交，文档更新是变更完成条件的一部分。

## 影响

- 所有后续变更遵循 `docs/development/git-workflow.md` 与 `changes/README.md`。
- 根 `AGENTS.md` 与 `CLAUDE.md` 纳入「开发约束边界」，明确禁止事项与文档路由。

## 验证

目录结构、README 说明、迁移后链接检查；本次规范化的任务清单见 `changes/completed/008-docs-structure-normalization/tasks.md`。
