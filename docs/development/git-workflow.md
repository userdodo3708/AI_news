# Git 工作流

## 1. 分支约定

| 分支 | 用途 |
|---|---|
| `main` | 稳定主分支，CI 必须通过；PR 合入 |
| `develop` | 可选集成分支（CI 已监听） |
| `ci/*`、`feat/*`、`fix/*`、`docs/*`、`chore/*` | 特性/修复/文档/工程分支，从 `main` 切出 |

- 当前默认 PR 目标为 `main`。
- 不直接向 `main` 推送未经验证的代码（紧急修复也走 PR/CI）。
- 合并前确保与 `main` 同步（rebase 或 merge），不要强推共享分支。

## 2. 提交信息

采用 Conventional Commits 风格（仓库历史已使用）：

```text
<type>(<scope>): <简短中文摘要>

<可选正文：做了什么、为什么、验证结果>
```

`type`：`feat`、`fix`、`docs`、`chore`、`refactor`、`test`、`ci`、`perf`。
`scope` 可选：`collector`、`analyst`、`knowledge`、`trend`、`report`、`api`、`frontend`、`docs`、`ci` 等。

示例：
- `feat: P1 质量基线（信源样本/Playwright、评估金标流程、多 chunk 判重与话题发现）`
- `docs: 记录 P1 质量基线 CI 实跑结果（run 50065857290）`

## 3. 变更与文档联动（强制）

任何改动按类型同时提交以下文档：

| 改动类型 | 必填文档 |
|---|---|
| 任何代码/配置改动 | `/changes/<NNN-slug>/`（proposal/design/tasks/test-plan；小改动可单文件但含四项）+ `docs/changes/<NNN>-*.md` 影响分析与验证证据 |
| 需求新增/变更 | `docs/requirements/vX.Y.md` 或新版本 + `docs/requirements/features/` + 追踪矩阵更新 |
| API 变更 | `docs/api/interfaces/` + 集成测试 |
| 数据库结构/迁移 | `docs/database/schema.md` + `migrations.md` + Alembic revision + `schema.sql` |
| 架构层面决策（边界、存储、模型、安全方案等） | `docs/decisions/ADR-NNN-*.md`（只有架构层面改变才新增 ADR） |
| 测试策略/回归项变化 | `docs/testing/regression.md` + `test-cases/` |
| 计划/进度/技术债 | `/plans/current-phase.md`、`/plans/backlog.md`、`/plans/active/` |
| 关键节点轨迹埋点变化 | `docs/architecture/module-design/observability-trace-points.md` 先审核再并入规范 |

变更完成：`changes/active/<NNN>/` → `git mv` 到 `changes/completed/<NNN>/`；废弃 → `changes/archive/` 并写明原因。`docs/changes/` 为长期沉淀，不删除。

## 4. 分阶段计划落地流程

1. 在 `plans/` 登记阶段计划（`plans/active/phase-xx-*.md`），更新 `plans/current-phase.md`。
2. 拆分变更到 `changes/active/<NNN>/`，明确任务与测试方案。
3. 实现 + 测试 + 文档同步，CI 通过。
4. 完成后变更目录移入 `completed/`，阶段计划移入 `plans/archive/`，更新 `CHANGELOG.md` 与 `plans/current-phase.md`。

## 5. PR 与 CI 要求

- PR 描述：目的、主要改动、影响范围、验证命令与结果、关联变更目录/需求 ID。
- 必须通过 `.github/workflows/ci.yml` 5 个 job（常规 4 个必须 success）：
  1. `backend`：ruff + 单元测试（`pytest -q -m "not db"`）
  2. `backend-db`：pgvector 服务 + `schema.sql` + 全量 pytest + 评估回归门禁（`eval_regression.py --compare --fail-on-regression --max-regression 0.05`；无历史批次自动跳过）
  3. `frontend`：`npm ci` + typecheck + build
  4. `compose-config`：默认与 `frontend` profile 的 compose config 校验
  5. `llm-smoke`（可选手动触发，需 Secrets `LLM_*`）
- 不提交密钥/`.env`/本地数据；不绕过测试或在测试中硬编码生产密钥。

## 6. 版本与发布记录

- 版本级变更写入根目录 [CHANGELOG.md](../../CHANGELOG.md)。
- 生产发布遵循 [deployment.md](deployment.md)（备份 → 安全自检 → 迁移 → 启动 → 冒烟）。
