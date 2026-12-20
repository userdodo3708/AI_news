# 变更管理规范（changes/）

本目录用于 **增量开发与变更的过程跟踪**。项目开发计划在 `/plans`，长期技术知识（架构、决策、需求、模块改动影响分析）在 `/docs`。

## 1. 目录结构

```text
changes/
├── README.md                 # 本规范
├── active/                   # 正在进行的变更
│   └── NNN-kebab-slug/
│       ├── proposal.md       # 变更目的与需求（背景、目标、范围、验收）
│       ├── design.md         # 技术设计与影响分析（模块、表、API、任务、配置、风险）
│       ├── tasks.md          # 具体执行任务（清单 + 状态）
│       └── test-plan.md      # 验收与测试方案（命令、用例、结果）
├── completed/                # 已完成的变更（保持同结构；小变更可合并为 README.md）
└── archive/                  # 废弃或取消的变更（附原因）
```

## 2. 何时必须建变更记录

任何会影响以下之一的改动都必须新建/更新变更记录：

- 业务代码（backend/frontend）、数据库结构/迁移、API 契约、Celery 任务/调度；
- 配置/版本号（评分、热度、检测器、定价、提示词版本）、依赖 extra；
- 采集信源、评估集/指标、安全与权限、部署脚本/CI；
- 目录结构或文档治理规范。

纯错别字修正、无行为影响的注释可豁免，但需在提交说明中说明。

## 3. 编号与命名

- 编号 `NNN` 三位递增（001、002…），不复用、不跳号回收。
- slug 为 kebab-case 英文短名，如 `009-tool-system-refactor`。
- 同一变更可包含多个小提交；不要为每次提交新建编号。

## 4. 状态流转

```text
active/NNN-slug  ──► completed/NNN-slug   （验收通过）
                 └─► archive/NNN-slug     （取消/废弃，写明原因与已产生的部分改动）
```

- 完成时用 `git mv changes/active/NNN-slug changes/completed/NNN-slug`，不删除历史。
- 同时在 `docs/changes/NNN-*.md` 沉淀长期的设计与影响分析（必须，不可用过程记录替代）。
- 更新 `plans/current-phase.md`、`docs/requirements/traceability-matrix.md` 状态、必要时 `docs/decisions/`（仅架构改变）、`CHANGELOG.md`。

## 5. 必填内容检查表

### proposal.md
- [ ] 背景/问题、关联需求 ID 或技术债编号
- [ ] 目标与范围（含不做什么）
- [ ] 验收标准（可验证）

### design.md
- [ ] 方案与关键流程/接口/数据结构
- [ ] 影响分析：数据库/迁移、API、Celery/Beat、配置与版本号、前端、性能与成本、安全与合规
- [ ] 兼容/降级/回滚方案
- [ ] 是否需要 ADR；是否需要更新 requirements/architecture/api/database/testing 文档

### tasks.md
- [ ] 任务拆解、负责人（可留空）、状态（待办/进行中/完成）
- [ ] 文档同步任务
- [ ] 风险与依赖

### test-plan.md
- [ ] 单元/集成/前端/评估/手工验证项（参考 `docs/testing/regression.md`）
- [ ] 实际执行的命令与结果（通过/失败/跳过原因）
- [ ] 遗留问题与技术债登记

## 6. 已完成变更索引

| 编号 | 名称 | 完成日期 | 摘要 |
|---|---|---|---|
| [001](completed/001-initial-foundation/README.md) | initial-foundation | 2026-12-14 | 阶段 0 工程地基：schema/Alembic、信源、Compose、前端脚手架、冒烟、CI |
| [002](completed/002-phase1-mvp/README.md) | phase1-mvp | 2026-12-15 | 一期 MVP：Runtime/Orchestrator/Collector/Analyst/检索问答/日报/Reviewer/API/前端 |
| [003](completed/003-phase2-knowledge-trend/README.md) | phase2-knowledge-trend | 2026-12-16 | 二期：Knowledge/Trend Agent、趋势看板、周报深化、单条解读与重点推荐、评估扩展 |
| [004](completed/004-phase3-subscription-graph-policy-mcp/README.md) | phase3-subscription-graph-policy-mcp | 2026-12-16 | 三期：订阅通知、图谱、政策信源、MCP、部署手册 |
| [005](completed/005-auth-rbac/README.md) | auth-rbac | 2026-12-17 | 认证与 RBAC、前端登录与 token 刷新 |
| [006](completed/006-cost-pricing-and-release-hardening/README.md) | cost-pricing-and-release-hardening | 2026-12-17 | 单价表与 cost_usd、默认密码治理、评估 CI 门禁、生产安全认证 |
| [007](completed/007-p1-quality-baseline/README.md) | p1-quality-baseline | 2026-12-17 | 信源样本/Playwright、评估金标流程、多 chunk 判重、实体向量合并、话题发现与阈值校准 |
| [008](completed/008-docs-structure-normalization/proposal.md) | docs-structure-normalization | 2026-12-19 | 文档结构规范化：docs/plans/changes 分层治理与约束边界 |
| [009](completed/009-snapshot-retention-cleanup/proposal.md) | snapshot-retention-cleanup | 2026-12-20 | 快照保留期清理（TD-D11）：删除语义、维护任务/Beat/脚本、dry-run 与审计 |
| [010](completed/010-subscription-targeted-reconcile/proposal.md) | subscription-targeted-reconcile | 2026-12-20 | 订阅命中触发定向知识复核（TD-D24）：目标传递、任务注入与定向 reconcile |
| [011](completed/011-more-sources-batch2/proposal.md) | more-sources-batch2 | 2026-12-20 | 第四批 7 个扩展信源接入（TD-14 余项）：健康检查、fixtures、seed |
| [012](completed/012-external-signals-expansion/proposal.md) | external-signals-expansion | 2026-12-20 | 外部信号扩展 HF/Reddit（TD-D22）与迁移 `0004_reddit_comments` |
| [013](completed/013-knowledge-conflict-recall/proposal.md) | knowledge-conflict-recall | 2026-12-20 | 知识冲突向量召回 + LLM 判定（TD-D23） |
| [014](completed/014-topic-report/proposal.md) | topic-report | 2026-12-20 | 专题报告模板与 LLM 编辑摘要（TD-04） |

## 7. 模板

新建目录时复制 `active/` 下任一目录的四个文件并按实际内容改写；模板最小骨架见 `docs/development/git-workflow.md`。
