# 项目结构规范与目录职责

> 本文件是「目标结构规范」与「仓库当前布局」的对照基线。新增文件必须落在对应职责目录；变更目录结构需同步本文件与 README。

## 1. 顶层结构规范

```text
project/
│
├── AGENTS.md                    # 开发约束边界（所有 Agent/协作者必读）
├── CLAUDE.md                    # 同上，Claude Code 入口（与 AGENTS.md 保持同步）
├── README.md                    # 项目入口、架构与文档体系说明
├── CHANGELOG.md                 # 版本级变更日志
├── schema.sql                   # 数据库建表基线（CI 初始化与 Alembic 基线依赖，保留根目录）
├── sources.md                   # 信源清单、分级与合规约定
├── .env.example                 # 环境变量模板
├── .env.production.example      # 生产环境模板
│
├── docs/                        # 项目技术文档中心
│   ├── README.md                # 文档地图
│   ├── requirements/            # 需求文档：overview / v1.0 / v2.0 / v3.0 / features/ / 追踪矩阵
│   ├── architecture/            # 系统架构：overview / system-architecture / backend / frontend / project-structure / module-design/
│   ├── api/                     # API 文档：overview + interfaces/<domain>.md
│   ├── database/                # 数据库：overview / schema / migrations
│   ├── development/             # 开发规范：coding-standards / git-workflow / testing-guide / agent-development / deployment
│   ├── testing/                 # 测试体系：test-strategy / regression / test-cases/
│   ├── decisions/               # 架构决策记录 ADR + review-decisions（Q1~Q20）
│   └── changes/                 # 模块/需求级改动设计与技术影响分析（永久沉淀）
│
├── plans/                       # 项目开发计划（必须录入）
│   ├── roadmap.md               # 长期路线图与里程碑
│   ├── current-phase.md         # 当前阶段状态与下一步
│   ├── backlog.md               # 技术债与遗留问题（TD-*）
│   ├── active/                  # 正在执行的开发计划
│   └── archive/                 # 已完成/历史计划与基线文档
│
├── changes/                     # 增量开发与变更记录（过程跟踪）
│   ├── README.md                # 变更管理规范
│   ├── active/<NNN-slug>/       # proposal.md / design.md / tasks.md / test-plan.md
│   ├── completed/<NNN-slug>/    # 已完成变更
│   └── archive/                 # 废弃或取消的变更
│
├── backend/                     # 后端服务（Python + FastAPI + Celery）
│   ├── pyproject.toml / alembic.ini / alembic/
│   ├── app/                     # core / api/v1 / db / runtime / graph / agents / collectors / pipeline / prompts / services / workers / mcp
│   ├── scripts/                 # 运维、种子、健康检查、评估、安全自检脚本（对应规范中的根 scripts/）
│   └── tests/                   # unit / integration / fixtures（对应规范中的根 tests/）
│
├── frontend/                    # 前端（Next.js 15 App Router）
│   ├── package.json / next.config.ts / tsconfig.json
│   └── src/{app,components,lib}/
│
└── deploy/                      # Docker Compose、Dockerfile、生产覆盖文件
```

## 2. 规范与现状的对应关系

| 规范位置 | 仓库实际位置 | 说明 |
|---|---|---|
| `tests/` | `backend/tests/` | pytest 配置 `testpaths=["tests"]` 位于 `backend/pyproject.toml`，保持后端独立可测；不迁移到根目录 |
| `scripts/` | `backend/scripts/` | 脚本依赖后端包与 `pythonpath=["."]`，保持 `backend/` 内运行 |
| `schema.sql` / `sources.md` | 根目录 | CI、Alembic、脚本、文档大量引用，保留根目录为权威位置 |
| `docs/DEPLOYMENT.md` 等历史文档 | 已迁移到新目录 | 原路径保留跳转说明文件，避免外部链接失效 |
| `docs/source-health-report*.json` | 保持在 `docs/` 根 | 脚本输出与历史命令引用路径不变 |
| 根 `DEVELOPMENT_PLAN.md` | `plans/archive/development-plan-v0.5.md` | 原路径保留跳转说明 |

## 3. 目录职责与约束

### 3.1 docs/

| 目录 | 放什么 | 不放什么 |
|---|---|---|
| `requirements/` | 版本需求、功能拆分、追踪矩阵 | 技术实现细节 |
| `architecture/` | 架构图、模块边界、目录规范、模块设计 | 需求状态、变更过程 |
| `api/` | 接口约定、请求/响应、权限 | 业务需求论证 |
| `database/` | 表字典、迁移规则、向量约束 | ORM 实现细节 |
| `development/` | 编码规范、Git 流程、测试指南、Agent 开发规范、部署运维 | 一次性排期计划 |
| `testing/` | 测试策略、回归清单、用例目录 | 临时调试记录 |
| `decisions/` | ADR（架构层面改变才改）、评审决议 | 普通功能改动 |
| `changes/` | 模块/需求改动的设计、影响分析、验证证据 | 过程进度跟踪（放 `/changes`） |

### 3.2 plans/

- `roadmap.md`：长期路线图、阶段目标、风险。
- `current-phase.md`：当前阶段状态、已完成/进行中/下一步、测试门禁。
- `active/phase-xx-*.md`：正在执行的阶段计划。
- `archive/`：历史计划与基线（开发计划、实施计划、阶段进度、完成度报告）。
- `backlog.md`：技术债 TD-* 台账。

### 3.3 changes/

- 一个变更一个目录：`{NNN}-{kebab-slug}/`，编号递增不复用。
- `active/` 进行中；完成后 `git mv` 到 `completed/`；废弃移入 `archive/` 并说明原因。
- 必填：`proposal.md`（目的与需求）、`design.md`（技术设计与影响分析）、`tasks.md`（执行任务）、`test-plan.md`（验收与测试方案）。小改动可合并为单文件，但必须包含同样四项信息。

### 3.4 backend/app/

| 子目录 | 允许 | 禁止 |
|---|---|---|
| `api/v1/` | 路由、鉴权依赖、参数校验、序列化 | 复杂业务逻辑、直接拼 SQL |
| `services/` | 可复用业务逻辑与纯函数 | 依赖 FastAPI Request/Response |
| `agents/` | 单 Agent 业务编排、调用 services/runtime | 修改 LangGraph 图状态机 |
| `runtime/` | Agent Loop、工具白名单、预算、上下文、步骤记录 | 决定节点间跳转 |
| `graph/` | 状态定义、节点编排、检查点、人工中断 | 具体业务规则 |
| `collectors/` / `pipeline/` | 适配器、解析、去重、分块、证据校验 | 调用 LLM 做事实改写（Collector 不调用 LLM） |
| `prompts/` | 版本化提示词常量/构造 | 运行时拼接密钥 |
| `workers/` | Celery 配置、任务、调度 | 同步接口业务逻辑副本 |
| `db/` | ORM 模型、会话 | 业务查询（放 services/agents） |
| `core/` | 配置、客户端、安全、观测 | 领域模型 |

### 3.5 文件命名

- Python：模块 `snake_case.py`；类 `PascalCase`；函数/变量 `snake_case`；常量 `UPPER_SNAKE_CASE`。
- 测试：`backend/tests/unit/test_<topic>.py`、`backend/tests/integration/test_<phase>_db.py`。
- 迁移：`backend/alembic/versions/NNNN_<slug>.py`。
- 文档：`kebab-case.md`；ADR `ADR-NNN-<slug>.md`；变更目录 `NNN-<slug>/`。
- 信源验收样本：`backend/tests/fixtures/sources/<source_seed_key>.<ext>`。
