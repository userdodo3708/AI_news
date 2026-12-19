# 008 文档结构规范化 — Test Plan

本变更不改运行代码，验收以文档结构、链接、一致性与仓库范围校验为主。

## 1. 结构校验

- [x] 目标目录树存在：`docs/{requirements,architecture,api,database,development,testing,decisions,changes}`、`plans/{active,archive}`、`changes/{active,completed,archive}`。
- [x] `docs/architecture/project-structure.md` 中列出的每个目录/文件真实存在（或明确为归档/映射）。
- [x] `plans/` 包含 roadmap、current-phase、active、archive、backlog。
- [x] `changes/` 包含 README、active/、completed/001~008（008 为本次变更四件套）、archive。
- [x] 根目录含 AGENTS.md、CLAUDE.md、README.md、CHANGELOG.md。

## 2. 迁移与跳转校验

- [x] 9 个迁移文档在新路径可读，内容完整（git mv 保留历史）。
- [x] 原路径存在跳转说明文件（根 `DEVELOPMENT_PLAN.md`、`docs/PROGRESS.md`、`docs/IMPLEMENTATION-PLAN.md`、`docs/TECHNICAL-DEBT.md`、`docs/COMPLETION-REPORT.md`、`docs/REQUIREMENT_TRACEABILITY_MATRIX.md`、`docs/review-decisions.md`、`docs/DEPLOYMENT.md`、`docs/langfuse-trace-points.md`）。
- [x] `docs/source-health-report*.json` 仍在原路径，脚本默认路径不受影响。

## 3. 链接与内容校验（脚本）

用脚本扫描新生成/修改的 markdown 中的相对链接 `](path)`：
- [x] 所有相对路径指向存在的文件/目录（跳过外部 URL、锚点）。
- [x] 新文档中引用的代码路径真实存在（如 `backend/app/...`、`frontend/src/...`）。

## 4. 一致性校验

- [x] `AGENTS.md` 与 `CLAUDE.md` 内容一致（diff 为空）。
- [x] README 目录树与实际结构一致；状态基线数字（321 passed、304 单元、17 DB、76/18/1、CI run `50065857290`、18 源）与 `plans/current-phase.md`/RTM 一致。
- [x] 需求 ID、表数量（27）、路由数量（16 前端页面）、Beat 12 项与代码一致。
- [x] 没有编造未在代码/文档中出现的能力；未实现接口在 API 文档中标注。

## 5. 仓库范围校验

- [x] `git status` 中只有 docs/、plans/、changes/、AGENTS.md、CLAUDE.md、README.md、CHANGELOG.md 及迁移文件；无 `backend/`、`frontend/`、`deploy/`、`schema.sql`、`.github/` 改动。
- [x] 测试不因文档变更需要重跑（可选：确认 CI 配置文件未变）。
- [x] 不提交 `.env` 或密钥。

## 6. 执行记录（2026-12-19）

| 项 | 命令/方法 | 结果 |
|---|---|---|
| Markdown 相对链接全量扫描 | Python 遍历仓库 `.md` 并校验 `](path)` 目标存在 | 128 个 Markdown 文件，**0 个失效链接** |
| 引用路径抽查 | 提取新文档中 `backend/`、`frontend/`、`docs/`、`plans/`、`changes/` 路径并校验存在 | 仅 3 处历史文档既有引用/占位符（`docs/threshold-calibration.json`、`docs/requirements/vX.Y.md`、`backend/app/workers/beat_schedule.py`），不在本次新增文档正文 |
| 根文档一致性 | `diff -q AGENTS.md CLAUDE.md` | 无差异（同步） |
| 代码范围 | `git status --short` 过滤 `backend/ frontend/ deploy/ schema.sql .github` | 无代码改动 |
| 迁移与跳转 | 检查 9 个迁移新路径与旧路径跳转文件 | 全部存在 |
| 目录结构 | 检查 docs/requirements、architecture、api、database、development、testing、decisions、changes 与 plans/、changes/ | 全部存在 |
| 关键数量核对 | 27 表（schema.sql）、5 个 `vector(1024)`、3 个 HNSW、16 前端路由、12 项 Beat、321 passed/304 单元/17 DB、76/18/1 | 与代码/最新文档一致 |

### 环境说明

- 本次仅文档变更，未重跑 pytest/ruff/前端构建（代码与 CI 配置未改动）；测试基线沿用 2026-12-17 已验证结果（CI run `50065857290`）。
