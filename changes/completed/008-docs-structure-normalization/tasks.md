# 008 文档结构规范化 — Tasks

| # | 任务 | 状态 |
|---|---|---|
| 1 | 盘点仓库结构、代码模块、API 路由、表结构、CI、测试与既有文档 | ✅ |
| 2 | 创建 `docs/` 子目录、`plans/`、`changes/` 目录并用 `git mv` 迁移旧文档 | ✅ |
| 3 | 编写需求文档：overview、v1.0/v2.0/v3.0、features（8 篇）、追踪矩阵迁移 | ✅ |
| 4 | 编写架构文档：overview/system/backend/frontend/project-structure、module-design（13 篇） | ✅ |
| 5 | 编写 API 文档：overview + 10 个领域接口文档 | ✅ |
| 6 | 编写数据库文档：overview/schema/migrations | ✅ |
| 7 | 编写开发规范：coding-standards/git-workflow/testing-guide/agent-development；迁移 deployment | ✅ |
| 8 | 编写测试体系：test-strategy/regression/test-cases（5 篇） | ✅ |
| 9 | 编写决策记录：ADR README + ADR-001~013；迁移 review-decisions | ✅ |
| 10 | 编写 `docs/changes/` 9 篇技术影响分析 | ✅ |
| 11 | 编写 `plans/`：roadmap、current-phase、active phase-04、archive phase-00~03 | ✅ |
| 12 | 编写 `changes/`：README、008 active 四件套、completed 001~007、archive | ✅ |
| 13 | 为迁移旧路径写跳转文件（9 个） | ✅ |
| 14 | 更新 `README.md` 状态/目录/文档体系/开发规范/导航 | ✅ |
| 15 | 重写 `AGENTS.md` 与 `CLAUDE.md`（开发约束边界，保持同步） | ✅ |
| 16 | 新增 `CHANGELOG.md` | ✅ |
| 17 | 校验：目录完整性、链接有效性、根文档一致、`git status` 无代码改动 | ✅ |
| 18 | 完成后将本目录移入 `changes/completed/` 并更新索引 | ✅ |

## 风险与依赖

- 文档内容必须与代码一致：所有数字/路径在完成任务 17 时抽查。
- 不修改 backend/frontend/deploy/schema.sql/CI。
